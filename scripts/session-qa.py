#!/usr/bin/env python3
"""Print a session's questions and answers: what the operator asked and what the
agent said back, from its transcript, in order.

Usage:
  python3 scripts/session-qa.py [--transcript PATH | --session ID] [--since COMMIT]
                                [--tools] [--turns | --turn N | --dump DIR [--part-chars N]]
  python3 scripts/session-qa.py [--transcript PATH | --session ID] --call TOOL_USE_ID
  python3 scripts/session-qa.py [--transcript PATH] --predecessors [--any-branch]

An operator message is `## Q <timestamp>` with its text verbatim, an assistant
text block is `## A <timestamp>`, and a comment sent to Claude from an artifact
`## C <timestamp>`, condensed to the comment and where it was left. Thinking, tool results, hook context, skill bodies,
keepalive wakes, subagents' records and their hand-backs are left out. A typed
slash command, which the client stores in an envelope, is printed as
`/<name> <args>`. `--tools` adds one line per tool call, between the texts it
fell among.

The whole transcript is printed by default, since the request usually opens it,
well before any commit that could cut it. `--since COMMIT` starts at that
commit's committer time, compared with each record's timestamp.

Reading a session deeper, cheapest first: `--turns` opens every turn — each
operator message or artifact comment and what followed it — with a
`# Turn <n> · <k> tool calls` line; `--turn N` prints that turn alone with its
calls and their ids; `--call ID` prints one call's input and result in full.
`--dump DIR` writes the `--turns` text into DIR in parts a `Read` takes whole,
printing each part's path.
`--predecessors` lists the other sessions' transcripts beside this one whose
last record is on the checked-out branch, oldest first.

The checkpoint reviewer (`go/review.md`) reads the transcript through this: it can
settle what the operator asked without taking a launching agent's account of it.
`/revive` reads a cold predecessor's. The transcript defaults to the running
session's, found from `$CLAUDE_CODE_SESSION_ID`; a subagent sees its parent's id.

Exit status is non-zero when the transcript, the commit or the call cannot be
read. The record shape belongs to the client and is not documented, so a change
to it surfaces as an empty output on a transcript that is not.

Stdlib only — no third-party deps. Python 3.9+.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from itertools import groupby
from pathlib import Path
from typing import Iterator, List, NoReturn, Optional

from lib.session_transcript import (
    COMMAND_ENVELOPE,
    TranscriptError,
    artifact_comment,
    find_transcript,
    iter_records,
    operator_message,
    prompt_text,
)

SYNTHETIC_MODEL = "<synthetic>"
TOOL_SUMMARY_KEYS = ("command", "file_path", "path", "pattern", "skill", "description", "prompt")
TOOL_SUMMARY_CHARS = 140
OPENING_CHARS = 100
# A part is read whole in one `Read`, whose output is capped in tokens; a
# Cyrillic-heavy part runs at about two characters a token.
DUMP_PART_CHARS = 20_000


def _die(message: str) -> NoReturn:
    print(f"session-qa: {message}", file=sys.stderr)
    raise SystemExit(1)


def parse_time(raw: object) -> Optional[datetime]:
    if not isinstance(raw, str):
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


def commit_time(commit: str) -> datetime:
    result = subprocess.run(
        ["git", "log", "-1", "--format=%cI", commit], capture_output=True, text=True, check=False
    )
    found = parse_time(result.stdout.strip())
    if result.returncode != 0 or found is None:
        _die(f"cannot read the time of commit {commit!r}: {result.stderr.strip() or 'no such commit'}")
    return found


def question_text(content: object) -> str:
    text = prompt_text(content).strip()
    envelope = COMMAND_ENVELOPE.search(text)
    if envelope is not None:
        name = envelope.group(1).strip().lstrip("/")
        text = f"/{name} {envelope.group(2) or ''}".rstrip()
    return text


def tool_line(block: dict, with_id: bool = False) -> str:
    name = str(block.get("name") or "?")
    if with_id:
        name = f"{name} [{block.get('id') or '?'}]"
    tool_input = block.get("input")
    detail = ""
    if isinstance(tool_input, dict):
        for key in TOOL_SUMMARY_KEYS:
            value = tool_input.get(key)
            if isinstance(value, str) and value.strip():
                detail = " ".join(value.split())[:TOOL_SUMMARY_CHARS]
                break
    return f"- {name}: {detail}" if detail else f"- {name}"


# --- The conversation ---------------------------------------------------------


@dataclass(frozen=True)
class Entry:
    """One item of the conversation and the turn it fell in: every question or
    comment opens the next turn."""

    turn: int
    kind: str  # "Q", "A", "C" or "tool"
    stamp: str
    text: str = ""
    block: Optional[dict] = None


def entries(transcript: Path, since: Optional[datetime]) -> Iterator[Entry]:
    turn = 0
    for record in iter_records(transcript):
        if record.get("isSidechain"):
            continue
        stamp = record.get("timestamp")
        moment = parse_time(stamp)
        if since is not None and moment is not None and moment < since:
            continue
        commented = artifact_comment(record)
        asked = operator_message(record)
        if commented is not None:
            turn += 1
            yield Entry(turn, "C", commented[1], commented[0])
        elif asked is not None:
            turn += 1
            content, timestamp = asked
            yield Entry(turn, "Q", timestamp, question_text(content) or "(no text)")
        elif record.get("type") == "assistant":
            message = record.get("message")
            if not isinstance(message, dict) or message.get("model") == SYNTHETIC_MODEL:
                continue
            blocks = message.get("content")
            if not isinstance(blocks, list):
                continue
            for block in blocks:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text" and isinstance(block.get("text"), str):
                    if block["text"].strip():
                        yield Entry(turn, "A", stamp or "", block["text"].strip())
                elif block.get("type") == "tool_use":
                    yield Entry(turn, "tool", stamp or "", block=block)


def render(found: List[Entry], tools: bool, turns: bool, only: Optional[int]) -> Iterator[str]:
    calls = Counter(e.turn for e in found if e.kind == "tool")
    current: Optional[int] = None
    for entry in found:
        if only is not None and entry.turn != only:
            continue
        if turns and entry.turn != current:
            current = entry.turn
            yield f"# Turn {entry.turn} · {calls[entry.turn]} tool calls\n"
        if entry.kind == "tool":
            if tools and entry.block is not None:
                yield tool_line(entry.block, with_id=turns) + "\n"
        else:
            yield f"## {entry.kind} {entry.stamp}\n\n{entry.text}\n"


def dump(found: List[Entry], session: str, directory: Path, limit: int) -> Iterator[str]:
    """The `--turns` text in parts of at most `limit` characters, cut between
    turns, a longer turn being a part of its own. A part is named by the
    session's first timestamp so the files sort in time, and a re-dump replaces
    the session's earlier parts."""
    if not found:
        _die(f"nothing to dump for session {session}")
    turns = ["".join(c + "\n" for c in render(list(group), False, True, None)) for _, group in groupby(found, key=lambda e: e.turn)]
    parts: List[str] = []
    for text in turns:
        if parts and len(parts[-1]) + len(text) <= limit:
            parts[-1] += text
        else:
            parts.append(text)
    short = session[:8]
    stem = f"{found[0].stamp[:16].replace(':', '-')}-{short}"
    directory.mkdir(parents=True, exist_ok=True)
    for old in [*directory.glob(f"*-{short}.md"), *directory.glob(f"*-{short}-*.md")]:
        old.unlink()
    for number, text in enumerate(parts, start=1):
        path = directory / (f"{stem}.md" if len(parts) == 1 else f"{stem}-{number}.md")
        path.write_text(f"<!-- session {session} · part {number} of {len(parts)} -->\n\n{text}", encoding="utf-8")
        yield f"{path}  {len(text)} chars"


# --- One call -----------------------------------------------------------------


def result_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            b["text"] if isinstance(b.get("text"), str) else json.dumps(b)
            for b in content
            if isinstance(b, dict)
        )
    return json.dumps(content)


def call(transcript: Path, call_id: str) -> str:
    used: Optional[dict] = None
    result: Optional[str] = None
    for record in iter_records(transcript):
        message = record.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use" and block.get("id") == call_id:
                used = block
            elif block.get("type") == "tool_result" and block.get("tool_use_id") == call_id:
                result = result_text(block.get("content"))
    if used is None:
        _die(f"no tool call {call_id!r} in {transcript}")
    body = json.dumps(used.get("input"), indent=2, ensure_ascii=False)
    shown = result if result is not None else "(no result recorded)"
    return f"## Call {used.get('name')} {call_id}\n\n{body}\n\n## Result\n\n{shown}\n"


# --- The predecessors ---------------------------------------------------------


@dataclass(frozen=True)
class Session:
    id: str
    branch: str
    first: str
    last: str
    prompts: int
    opening: str


def summarize(transcript: Path) -> Optional[Session]:
    """What tells one transcript from its neighbours, or None for a session
    the operator never typed into."""
    branch, first, last, prompts, opening = "", "", "", 0, ""
    for record in iter_records(transcript):
        if record.get("isSidechain") or record.get("type") not in ("user", "assistant", "attachment"):
            continue
        stamp = record.get("timestamp")
        if isinstance(stamp, str) and stamp:
            first, last = first or stamp, stamp
        if isinstance(record.get("gitBranch"), str) and record["gitBranch"]:
            branch = record["gitBranch"]
        asked = operator_message(record)
        if asked is not None:
            prompts += 1
            if not opening:
                opening = " ".join(question_text(asked[0]).split())[:OPENING_CHARS]
    if not prompts:
        return None
    return Session(transcript.stem, branch, first, last, prompts, opening)


def current_branch() -> str:
    result = subprocess.run(["git", "branch", "--show-current"], capture_output=True, text=True, check=False)
    if result.returncode != 0 or not result.stdout.strip():
        _die("cannot tell the checked-out branch; pass --any-branch")
    return result.stdout.strip()


def predecessors(transcript: Path, branch: Optional[str]) -> Iterator[str]:
    found = [
        s
        for s in (summarize(p) for p in transcript.parent.glob("*.jsonl") if p != transcript)
        if s is not None and (branch is None or s.branch == branch)
    ]
    for s in sorted(found, key=lambda s: s.last):
        yield f"{s.id}  {s.branch}  {s.first} → {s.last}  {s.prompts} prompts  {json.dumps(s.opening, ensure_ascii=False)}"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Print a session's questions and answers from its transcript."
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--transcript",
        type=Path,
        help="the session .jsonl (default: found from CLAUDE_CODE_SESSION_ID)",
    )
    source.add_argument("--session", metavar="ID", help="the transcript of this session id")
    parser.add_argument("--since", metavar="COMMIT", help="start at this commit's committer time")
    parser.add_argument("--tools", action="store_true", help="add one line per tool call")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--turns", action="store_true", help="open each turn with its tool-call count")
    mode.add_argument("--turn", type=int, metavar="N", help="print turn N alone, with its calls' ids")
    mode.add_argument("--call", metavar="ID", help="print one tool call's input and result in full")
    mode.add_argument("--dump", type=Path, metavar="DIR", help="write the --turns text into DIR in parts")
    parser.add_argument(
        "--part-chars",
        type=int,
        default=DUMP_PART_CHARS,
        metavar="N",
        help=f"with --dump, the most characters a part holds (default {DUMP_PART_CHARS})",
    )
    mode.add_argument(
        "--predecessors", action="store_true", help="list the other sessions' transcripts beside this one"
    )
    parser.add_argument(
        "--any-branch", action="store_true", help="with --predecessors, list sessions on every branch"
    )
    args = parser.parse_args()

    try:
        transcript: Path = args.transcript or find_transcript(args.session)
    except TranscriptError as exc:
        _die(str(exc))
    if not transcript.is_file():
        _die(f"transcript not found: {transcript}")

    try:
        if args.predecessors:
            branch = None if args.any_branch else current_branch()
            out: Iterator[str] = predecessors(transcript, branch)
        elif args.call:
            out = iter([call(transcript, args.call)])
        else:
            since = commit_time(args.since) if args.since else None
            found = list(entries(transcript, since))
            if args.dump:
                out = dump(found, transcript.stem, args.dump, args.part_chars)
            else:
                turns = args.turns or args.turn is not None
                out = render(found, args.tools or args.turn is not None, turns, args.turn)
        for chunk in out:
            sys.stdout.write(chunk + "\n")
    except OSError as exc:
        _die(f"cannot read {transcript}: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
