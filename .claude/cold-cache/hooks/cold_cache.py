#!/usr/bin/env python3
"""`SessionStart` + `UserPromptSubmit` hook: stop the first prompt after the
prompt cache has expired and price the ways on. `.claude/cold-cache/CLAUDE.md`
carries why it reads what it reads.

Stdout is the interface: nothing lets the prompt through, a `block` decision
stops it, and `additionalContext` tells the model what a bare `!` resends. Stdlib only — Python 3.9+.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

# The ledger's lib is reached by path, as its own scripts reach it.
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / ".claude" / "costs"))

from lib.prices import parse_prices
from lib.restart import (
    SLICE,
    History,
    Session,
    context_of,
    epoch,
    fresh_break_even,
    fresh_saving_over,
    read_history,
    recache,
    session_of,
)

PRICES = ROOT / ".claude" / "costs" / "prices.json"
RESEND = "!"
# Hooks of one event run in parallel, so a bare `/merge` is the merge gate's to
# stop: it runs this guard itself on a decline, marking the event so.
MERGE = "/merge"
MERGE_GATE = ROOT / ".claude" / "merge-gate" / "hooks" / "merge_gate.py"
MERGE_GATE_DECLINED = "merge_gate_declined"
DEFAULT_MIN_USD = 0.30
DEFAULT_MARGIN = 0.10
# `REVIVE` in `.claude/keepalive/hooks/keepalive.py` too, the way back both
# offer; the keepalive's tests hold the two equal. Offered only where the skill
# ships, this guard being adoptable without it.
REVIVE = "/clear, then /revive"
REVIVE_SKILL = ROOT / ".claude" / "skills" / "revive" / "SKILL.md"

# The commands a cold cache lets through: the ways on that shed context, and the
# built-ins that make no model request over this session's context, aliases
# included, per https://code.claude.com/docs/en/commands. Skills, workflows and
# the built-ins that prompt the model are stopped like any other prompt. A
# command that never reaches `UserPromptSubmit` passes all the same, so the list
# can be exhaustive without knowing which ones arrive.
PASSES = frozenset(
    """
    compact clear reset new relay
    add-dir advisor agents android app artifacts auto-mode-setup autocompact
    bashes branch bug cd checkpoint chrome color config context continue copy
    cost design-login desktop diff effort exit export fast feedback focus
    heapdump help hooks ide import install-github-app install-slack-app ios
    keybindings list-agents login logout mcp memory mobile model output-style
    passes permissions allowed-tools plugin powerup privacy-settings quit radio
    rate-limit-options rc release-notes reload-plugins reload-skills
    remote-control remote-env rename resume rewind sandbox scroll-speed settings
    setup-bedrock setup-vertex share skill-doctor skills stats status stickers
    stop tasks teleport terminal-setup theme tp tui undo upgrade usage
    usage-credits voice web-setup workflows
    """.split()
)


def passes(prompt: str) -> bool:
    words = prompt.strip().split()
    return bool(words) and words[0].startswith("/") and words[0][1:] in PASSES


# --- The two events -----------------------------------------------------------


@dataclass(frozen=True)
class State:
    """`tmp/cold-cache/` under the project: the resume's reading, and the block
    last raised — the response it was raised against and the prompt it stopped."""

    dir: Path
    session: str

    @property
    def flag(self) -> Path:
        return self.dir / f"{self.session}.json"

    @property
    def blocked(self) -> Path:
        return self.dir / f"{self.session}.blocked"

    @property
    def images(self) -> Path:
        return self.dir / f"{self.session}.images"

    def last_block(self) -> Dict[str, Any]:
        return json.loads(self.blocked.read_text()) if self.blocked.exists() else {}


def keep_images(event: Dict[str, Any], state: State, since: float) -> List[str]:
    """Copy the stopped prompt's attachments where `!` can hand them on: the
    images Claude Code saved beside `scratchpad_dir` after `since`, the last
    response."""
    scratchpad = event.get("scratchpad_dir")
    source = Path(scratchpad).parent / "images" if isinstance(scratchpad, str) and scratchpad else None
    if state.images.exists():
        shutil.rmtree(state.images)
    if source is None or not source.is_dir():
        return []
    fresh = sorted(
        (p for p in source.iterdir() if p.is_file() and p.stat().st_mtime > since),
        key=lambda p: (len(p.stem), p.stem),
    )
    if fresh:
        state.images.mkdir(parents=True)
    return [str(shutil.copy2(p, state.images / p.name)) for p in fresh]


def on_session_start(event: Dict[str, Any], state: State) -> None:
    if event.get("source") in ("resume", "fork") and event.get("prompt_cache_likely_expired") is True:
        state.dir.mkdir(parents=True, exist_ok=True)
        fields = ("context_tokens", "estimated_cache_write_usd")
        state.flag.write_text(json.dumps({**{k: event.get(k) for k in fields}, "written_at": time.time()}))
    else:
        state.flag.unlink(missing_ok=True)


def read_flag(state: State, last_at: Optional[float]) -> Optional[Dict[str, Any]]:
    """The resume's own reading, while no response has landed since it."""
    if not state.flag.exists():
        return None
    data = json.loads(state.flag.read_text())
    if last_at is not None and last_at > data["written_at"]:
        state.flag.unlink()
        return None
    return data


def kilo(tokens: float) -> str:
    return f"{tokens / 1000:.0f}k"


# --- The stop's text, one helper per figure set, which the tests build on -----


def priced_offer(carry_usd: float, fresh_usd: float, break_even: int) -> str:
    # A reorientation dearer than the re-cache wins only past `break_even`.
    short = f" (for under ~{kilo(break_even)} tokens of work, continuing here is cheaper)" if break_even else ""
    return (
        f"Over the next {kilo(SLICE)} of context, continuing here costs ~${carry_usd:.2f}."
        f" The same amount of work in a new session costs ~${fresh_usd:.2f}{short}."
    )


def estimated_offer(claude_code_usd: float, context: int) -> str:
    return (
        f"Continuing costs ~${claude_code_usd:.2f} ({kilo(context)} tokens) to re-cache by Claude Code's"
        " estimate; this model has no row in the price table to price a new session."
    )


def unpriced_offer(context: int) -> str:
    return f"Continuing re-caches {kilo(context)} tokens; this model has no row in the price table to price either way."


def stop_text(offer: str, images: int) -> str:
    lines = [
        "🪫 PROMPT CACHE EXPIRED.",
        offer,
        f'Consider starting a new session, or send any message to continue here. A bare "{RESEND}" will do.',
    ]
    if REVIVE_SKILL.is_file():
        lines.append(f"Or type {REVIVE} to pick this session up in a fresh one.")
    if images:
        lines.append(f'Its attached images ({images}) go with "{RESEND}" too.')
    return " ".join(lines)


def reason(context: int, priced: Optional[Session], claude_code_usd: Optional[float], images: int) -> str:
    if priced is not None:
        saving = fresh_saving_over(priced, SLICE)
        # Stopped only on a positive saving over `SLICE`, so it does break even.
        break_even = fresh_break_even(priced) or 0
        offer = priced_offer(saving.carry, saving.carry - saving.usd, break_even)
    elif claude_code_usd is not None:
        offer = estimated_offer(claude_code_usd, context)
    else:
        offer = unpriced_offer(context)
    return stop_text(offer, images)


def price(transcript: Path, history: History, context: int, project: Path) -> Optional[Session]:
    prices = parse_prices(PRICES.read_text(encoding="utf-8"))
    return session_of(transcript, history, context, prices, project, relay=False)


def outclassed(s: Session, margin: float) -> bool:
    """The fresh session saves nothing, or under `margin` of the re-cache, over
    the next `SLICE`, so the stop has no real choice to offer."""
    saving = fresh_saving_over(s, SLICE)
    return saving.usd <= 0 or saving.usd < margin * recache(s)


@dataclass(frozen=True)
class Verdict:
    """What the hook prints: a block's reason, or context for a prompt it passes."""

    block: Optional[str] = None
    context: Optional[str] = None


def resent(state: State) -> Verdict:
    """A bare `!` stands for the stopped prompt and its images, which the model is told."""
    block = state.last_block()
    stopped = block.get("prompt")
    if not isinstance(stopped, str):
        return Verdict()
    images = block.get("images") or []
    attached = (
        "\n\nIt came with these attached images, which only reach you if you `Read` each one before acting on it:\n"
        + "\n".join(images)
        if images
        else ""
    )
    return Verdict(
        context=(
            f"The operator's `{RESEND}` resends the prompt the cold-cache guard stopped. Act on"
            f" that prompt exactly as if they had sent it again, verbatim:\n\n{stopped}{attached}"
        )
    )


def on_prompt(event: Dict[str, Any], state: State, min_usd: float, margin: float, project: Path) -> Verdict:
    prompt = event.get("prompt") or ""
    if prompt.strip() == RESEND:
        return resent(state)
    if prompt.strip() == MERGE and MERGE_GATE.is_file() and not event.get(MERGE_GATE_DECLINED):
        return Verdict()
    transcript = Path(event.get("transcript_path") or "")
    if passes(prompt) or not transcript.is_file():
        return Verdict()
    clock = read_history(transcript, foreign=True)
    if clock is None:
        return Verdict()
    last_at = epoch(clock.last.timestamp)
    flag = read_flag(state, last_at)
    if state.last_block().get("after") == clock.last.message_id:
        state.flag.unlink(missing_ok=True)
        return Verdict()

    now = time.time()
    if flag is not None:
        context = flag["context_tokens"]
    elif last_at is not None and now - last_at > clock.ttl:
        context = context_of(clock.last)
    else:
        return Verdict()

    # Priced on the session's own responses; a file holding only another
    # session's has none.
    history = read_history(transcript)
    priced = price(transcript, history, context, project) if history else None
    claude_code_usd = flag.get("estimated_cache_write_usd") if flag else None
    cost = recache(priced) if priced else claude_code_usd
    if (cost is not None and cost < min_usd) or (priced is not None and outclassed(priced, margin)):
        return Verdict()

    state.dir.mkdir(parents=True, exist_ok=True)
    images = keep_images(event, state, since=last_at or 0.0)
<<<<<<< HEAD
    state.blocked.write_text(json.dumps({"after": history.last.message_id, "prompt": prompt, "images": images}))
    return Verdict(block=reason(context, priced, claude_code_usd, len(images)))
=======
    state.blocked.write_text(json.dumps({"after": clock.last.message_id, "prompt": prompt, "images": images}))
    return Verdict(block=reason(context, priced, claude_code_usd, len(images), revive))
>>>>>>> origin/main


def main() -> None:
    if os.environ.get("MUTHUR_COLD_CACHE_GUARD") == "off":
        return
    try:
        min_usd = float(os.environ.get("MUTHUR_COLD_CACHE_MIN_USD", DEFAULT_MIN_USD))
    except ValueError:
        print("cold-cache: MUTHUR_COLD_CACHE_MIN_USD must be a number of dollars; no check made.", file=sys.stderr)
        return
    try:
        margin = float(os.environ.get("MUTHUR_COLD_CACHE_MARGIN", DEFAULT_MARGIN))
    except ValueError:
        print("cold-cache: MUTHUR_COLD_CACHE_MARGIN must be a fraction, e.g. 0.10; no check made.", file=sys.stderr)
        return
    event = json.load(sys.stdin)
    session = event.get("session_id") or ""
    if not session or "/" in session or session.startswith("."):
        return
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or ROOT)
    state = State(project / "tmp" / "cold-cache", session)
    kind = event.get("hook_event_name")
    if kind == "SessionStart":
        on_session_start(event, state)
    elif kind == "UserPromptSubmit":
        verdict = on_prompt(event, state, min_usd, margin, project)
        if verdict.block is not None:
            print(json.dumps({"decision": "block", "reason": verdict.block}))
        elif verdict.context is not None:
            out = {"hookEventName": "UserPromptSubmit", "additionalContext": verdict.context}
            print(json.dumps({"hookSpecificOutput": out}))


if __name__ == "__main__":
    main()
