#!/usr/bin/env python3
"""Keep an idle session's one-hour prompt cache warm. Two entry points,
`.claude/keepalive/CLAUDE.md` carrying the contract:

- `UserPromptSubmit` hook (no arguments, the event on stdin): ends the idle
  spell on an operator prompt, and tells the model whether to start or stop a
  watcher and how to answer a wake.
- `keepalive.py watch <session_id> <transcript_path>`: the watcher, run as a
  background Bash task. It exits once the cache is `lead` seconds from expiry,
  and that exit is the wake.

Stdlib only — Python 3.9+.
"""

from __future__ import annotations

import fcntl
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any, Dict, List, Optional

# The ledger's lib is reached by path, as its own scripts reach it.
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / ".claude" / "costs"))

from lib.restart import TTL_1H, epoch, read_history

DEFAULT_RENEWALS = 0
DEFAULT_LEAD = 300
POLL = 30
# The Bash tool's cap on a background command, in seconds. The watcher exits
# under it, since reaching it stops the watcher with a notice of its own.
BASH_CAP = 7200
LIFETIME = BASH_CAP - 200
# Opens the watcher's task description, so a wake's notice — and a restart's
# list of stopped tasks — carries it into `UserPromptSubmit`, which must not
# read either as the operator coming back.
MARK = "Cache keepalive"
TASK = f"{MARK} watcher"
HOOK = Path(__file__).resolve()
# Seconds the hook waits on `git` and `gh` before treating the branch as live.
PROBE_TIMEOUT = 5


@dataclass(frozen=True)
class State:
    """`tmp/keepalive/` under the project: the wakes spent this idle spell,
    whether the last watcher exited as a wake, and the lock a live watcher
    holds."""

    dir: Path
    session: str

    @property
    def file(self) -> Path:
        return self.dir / f"{self.session}.json"

    @property
    def lock(self) -> Path:
        return self.dir / f"{self.session}.lock"

    @property
    def period_knob(self) -> Path:
        return self.dir / "period"

    def read(self) -> Dict[str, Any]:
        try:
            return json.loads(self.file.read_text())
        except (OSError, ValueError):
            return {}

    def write(self, data: Dict[str, Any]) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps(data))


def lock(path: Path) -> Optional[IO[str]]:
    """The exclusive lock on `path`, held while the returned file stays open,
    or None while another process holds it. The kernel drops a lock with its
    holder however that process dies, a container restart included."""
    path.parent.mkdir(parents=True, exist_ok=True)
    held = path.open("a")
    try:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        held.close()
        return None
    return held


def running(state: State) -> bool:
    # A watcher starting while the probe holds the lock would exit at once;
    # none can, since the hook runs before the turn that starts one.
    probe = lock(state.lock)
    if probe is None:
        return True
    probe.close()
    return False


# --- The branch's PR ----------------------------------------------------------


def output(cmd: List[str], cwd: Path) -> Optional[str]:
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=PROBE_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout.strip() if proc.returncode == 0 else None


def landed(state: State, project: Path) -> bool:
    """Whether the checked-out branch's PR is merged or closed with HEAD at or
    behind its head. Commits past the PR, and any failure to tell, read as live.

    A landed answer is remembered against HEAD in the state file, so GitHub is
    asked once per commit rather than once per turn."""
    head = output(["git", "rev-parse", "HEAD"], project)
    if head is None:
        return False
    if state.read().get("landed") == head:
        return True
    raw = output(["gh", "pr", "view", "--json", "state,headRefOid"], project)
    try:
        pr = json.loads(raw) if raw else None
    except ValueError:
        return False
    if not isinstance(pr, dict) or pr.get("state") not in ("MERGED", "CLOSED"):
        return False
    tip = pr.get("headRefOid")
    if not isinstance(tip, str):
        return False
    if head != tip and output(["git", "merge-base", "--is-ancestor", head, tip], project) is None:
        return False
    state.write({**state.read(), "landed": head})
    return True


# --- The watcher --------------------------------------------------------------


def deadline(transcript: Path, lead: int) -> Optional[float]:
    """When to wake, or None when there is nothing to keep warm: no response
    yet, or a five-minute cache no sane rate can bridge."""
    history = read_history(transcript) if transcript.is_file() else None
    if history is None or history.ttl != TTL_1H:
        return None
    # The TTL runs from the request's start, which the response's timestamp
    # follows; `lead` absorbs the gap.
    last = epoch(history.last.timestamp)
    return None if last is None else last + history.ttl - lead


def watch(state: State, transcript: Path, lead: int) -> int:
    held = lock(state.lock)
    if held is None:  # the session's watcher is already running
        return 0
    with held:
        return watch_locked(state, transcript, lead)


def watch_locked(state: State, transcript: Path, lead: int) -> int:
    start = time.time()
    state.write({**state.read(), "fired": False})
    try:
        period: Optional[float] = float(state.period_knob.read_text())
    except (OSError, ValueError):
        period = None
    seen, due = -1.0, None
    while time.time() - start < LIFETIME:
        if period is not None:
            due = start + period
        else:
            mtime = transcript.stat().st_mtime if transcript.is_file() else 0.0
            if mtime != seen:
                seen, due = mtime, deadline(transcript, lead)
        now = time.time()
        # Past the expiry itself the cache is already cold, and a wake would
        # pay the re-cache it exists to avoid: wait for the next response.
        if due is not None and due <= now < due + lead:
            data = state.read()
            state.write({**data, "wakes": int(data.get("wakes", 0)) + 1, "fired": True})
            return 0
        time.sleep(POLL if due is None or due <= now else max(1.0, min(POLL, due - now)))
    return 0


# --- The hook -----------------------------------------------------------------


def start_line(session: str, transcript: str) -> str:
    return (
        f"start the cache keepalive's watcher: one Bash call with `run_in_background: true`,"
        f" `timeout: {BASH_CAP * 1000}`, description `{TASK}`, command"
        f" `{HOOK} watch {session} {transcript}`."
    )


STOP = "the operator's message asks to stop the keepalive (\"стоп\", \"stop\", in any words)"
PARK_ASK = "the operator's message asks to park the session (\"запаркуй\", \"park it\", in any words)"
RELAY_PARK = "run `/relay park` per `.claude/skills/relay/SKILL.md`"
PARK = f"If {PARK_ASK}, {RELAY_PARK}."
# `REVIVE` in `.claude/cold-cache/hooks/cold_cache.py` too, the way back both
# offer under `MUTHUR_EXPERIMENTAL_REVIVE=on`; the tests hold the two equal.
REVIVE = "/clear, then /revive {session}"


def last_wake(renewals: int, session: str, lead: int, revive: bool) -> str:
    if not revive:
        return (
            f"{MARK}, last wake ({renewals} renewals spent): the prompt cache is about to expire"
            f" on an idle session, so {RELAY_PARK}:"
            " commit the summary, start no session, and end the reply with the `/relay take <branch>`"
            " line. Do not start the watcher again."
        )
    # `/revive` writes the summary later, in a fresh session, and only if
    # somebody comes back, so this wake commits nothing.
    way_back = REVIVE.format(session=session)
    minutes = max(1, round(lead / 60))
    return (
        f"{MARK}, last wake ({renewals} renewals spent): the prompt cache expires in about {minutes}"
        " minutes on an idle session. Do not park it and do not start the watcher again. Reply in the"
        " conversation's language with one line and nothing else: when the cache expires, and that"
        f" the way back after that is `{way_back}`"
        f' (e.g. "🕯 the cache expires in ~{minutes} min · after that: {way_back}").'
    )


def context(
    data: Dict[str, Any],
    alive: bool,
    done: bool,
    renewals: int,
    session: str,
    transcript: str,
    lead: int = DEFAULT_LEAD,
    revive: bool = False,
) -> Optional[str]:
    if alive:
        return (
            f"A {MARK.lower()} watcher is running. {PARK} If {STOP},"
            " stop it with TaskStop (its id is in the Bash result that started it)."
        )
    if done:
        if not data.get("fired"):
            return None
        return (
            f"{MARK}: this branch's PR is merged or closed, so this wake neither parks the session"
            " nor starts a watcher — there is nothing to summarize, and a commit here would sit on"
            " landed history. Reply in the conversation's language with one line and nothing else:"
            " the keepalive stopped because the branch's PR has landed."
        )
    spent = int(data.get("wakes", 0))
    if not data.get("fired"):
        return (
            f"As this turn's first action, {start_line(session, transcript)}"
            " It reads the transcript as the turn writes it, so its deadline follows the turn's last"
            f" response; carry on with the turn as usual once it has started. Skip it when {STOP},"
            f" or when {PARK_ASK}: then {RELAY_PARK} instead."
        )
    if spent > renewals:
        return last_wake(renewals, session, lead, revive)
    return (
        f"{MARK}, renewal {spent} of {renewals}: this turn exists only to keep the prompt cache warm, so "
        + start_line(session, transcript)
        + " Then reply in the conversation's language with one line and nothing else: the cache"
        " extended, which renewal of how many, and the two answers in plain words, no command names —"
        " a word to park the session (record it and stop extending) and a word to just stop"
        f' (e.g. "🕯 cache extended {spent}/{renewals} · say \'park\' to record it and stop'
        " extending, or 'stop' to just stop\")."
    )


def on_prompt(
    state: State,
    project: Path,
    prompt: str,
    renewals: int,
    session: str,
    transcript: str,
    lead: int = DEFAULT_LEAD,
    revive: bool = False,
) -> Optional[str]:
    alive = running(state)
    # Only a turn that would start a watcher or park asks; a live watcher's
    # turns cost nothing, and its wake asks then.
    done = not alive and landed(state, project)
    data = state.read()
    if MARK not in prompt:
        data["wakes"] = 0
    out = context(data, alive, done, renewals, session, transcript, lead, revive)
    data["fired"] = False
    state.write(data)
    return out


def setting(name: str, default: int) -> Optional[int]:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        value = -1
    if value < 0:
        print(f"keepalive: {name} must be a whole number; nothing armed.", file=sys.stderr)
        return None
    return value


def safe(session: str) -> bool:
    return bool(session) and "/" not in session and not session.startswith(".")


def main() -> int:
    if os.environ.get("MUTHUR_CACHE_KEEPALIVE") == "off":
        return 0
    renewals = setting("MUTHUR_CACHE_KEEPALIVE_RENEWALS", DEFAULT_RENEWALS)
    lead = setting("MUTHUR_CACHE_KEEPALIVE_LEAD", DEFAULT_LEAD)
    if renewals is None or lead is None:
        return 0
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or ROOT)
    home = project / "tmp" / "keepalive"
    if sys.argv[1:2] == ["watch"] and len(sys.argv) == 4:
        session, transcript = sys.argv[2], sys.argv[3]
        if not safe(session):
            return 0
        return watch(State(home, session), Path(transcript), lead)
    event = json.load(sys.stdin)
    session = event.get("session_id") or ""
    if event.get("hook_event_name") != "UserPromptSubmit" or not safe(session):
        return 0
    state = State(home, session)
    revive = os.environ.get("MUTHUR_EXPERIMENTAL_REVIVE") == "on"
    out = on_prompt(
        state, project, event.get("prompt") or "", renewals, session, event.get("transcript_path") or "", lead, revive
    )
    if out is not None:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": out}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
