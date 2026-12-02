"""Reading a Claude Code session transcript, for the scripts that do.

The record shape belongs to the client and is not documented, so what the
scripts need of it is kept here: where the transcript of the running session
lives, how a record reads as an operator's message, and how to walk the file
while the client is still appending to it. A change to the shape is fixed here
once, not in each script.

Imported as `from lib.session_transcript import …`; see `lib/github.py` for why
that resolves from any working directory. The name is not `transcript`, which
`.claude/costs/lib/` already uses: a process that loads both trees' `lib`
(a test loading a script and the keepalive hook) would resolve one to the other.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Callable, Iterator, Optional, Tuple

# `COMMAND_ENVELOPE` in `.claude/costs/lib/identity.py` is the same pattern; the
# costs tree is its own shipping group, so this copy is the one `scripts/`
# carries, and `test_session_qa.py` holds the two equal.
COMMAND_ENVELOPE = re.compile(
    r"<command-name>([^<]*)</command-name>(?:\s*<command-args>([^<]*)</command-args>)?"
)


class TranscriptError(Exception):
    """The transcript cannot be located; each script turns this into its failure."""


def find_transcript(session: Optional[str] = None) -> Path:
    """A session's transcript by its id, which is unique across project
    directories — the running session's, `$CLAUDE_CODE_SESSION_ID`, by default."""
    session = session or os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not session:
        raise TranscriptError("no CLAUDE_CODE_SESSION_ID; name the transcript with --transcript")
    if "/" in session or session.startswith("."):
        raise TranscriptError(f"not a session id: {session!r}")
    found = sorted((Path.home() / ".claude" / "projects").glob(f"*/{session}.jsonl"))
    if len(found) != 1:
        raise TranscriptError(f"expected one transcript for session {session}, found {len(found)}")
    return found[0]


def prompt_text(content: object) -> str:
    """The text of a message's content, a plain string or a list of blocks."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            block["text"]
            for block in content
            if isinstance(block, dict) and isinstance(block.get("text"), str)
        )
    return ""


def iter_records(
    transcript: Path, skipped: Optional[Callable[[int, str], None]] = None
) -> Iterator[dict]:
    """Every JSON object of the transcript's own session, in order. The client
    appends while this reads, so a half-written last line is passed over,
    reported to `skipped(line_number, why)` when given; the next read catches
    it.

    After `/clear` the client also appends the next session's records to the
    cleared one's file, each carrying that session's `sessionId`, so a record
    whose `sessionId` is not the file's name is another session's and is left
    out (`is_foreign`)."""
    with transcript.open(encoding="utf-8", errors="replace") as fh:
        for number, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                if skipped is not None:
                    skipped(number, "unparseable")
                continue
            if isinstance(record, dict) and not is_foreign(record, transcript.stem):
                yield record


# `is_foreign` in `.claude/costs/lib/transcript.py` is the same predicate; the
# costs tree is its own shipping group, so this copy is the one `scripts/`
# carries, and `test_session_qa.py` holds the two equal.
def is_foreign(record: object, session_id: Optional[str]) -> bool:
    """Whether a record is another session's than `session_id`'s."""
    if session_id is None or not isinstance(record, dict):
        return False
    return record.get("sessionId") not in (None, session_id)


def is_human(origin: object) -> bool:
    return isinstance(origin, dict) and origin.get("kind") == "human"


def message_content(record: dict) -> object:
    message = record.get("message")
    return message.get("content") if isinstance(message, dict) else None


def operator_message(record: dict) -> Optional[Tuple[object, str]]:
    """An operator's message as its content and timestamp, or None.

    A prompt that starts a turn is a `user` record; one sent mid-turn is folded
    into the running turn as a `queued_command` attachment. Both carry
    `origin.kind == "human"`, which is what tells them from a tool result, a
    skill body, a hook's context and a subagent's hand-back (the same
    attachment with `origin.kind == "peer"`). The content is a string, or a list
    of blocks when the message carries an image.
    """
    if record.get("type") == "user":
        if not is_human(record.get("origin")):
            return None
        content = message_content(record)
        timestamp = record.get("timestamp")
    elif record.get("type") == "attachment":
        attachment = record.get("attachment")
        if not isinstance(attachment, dict) or attachment.get("type") != "queued_command":
            return None
        if not is_human(attachment.get("origin")):
            return None
        content = attachment.get("prompt")
        timestamp = attachment.get("timestamp") or record.get("timestamp")
    else:
        return None
    if content is None:
        return None
    return content, str(timestamp or "")


ARTIFACT_COMMENT = "[Artifact comment"
COMMENT_QUOTE = re.compile(
    r"^=== BEGIN ARTIFACT COMMENT (\S+) ===\n(.*?)\n=== END ARTIFACT COMMENT \1 ===$", re.S | re.M
)
COMMENT_FIELD = re.compile(r"^(Artifact|Comment thread|Location|Selected text|Element): (.+)$", re.M)


def condense_comment(text: str) -> str:
    """The comment and where it was left, without the delivery's instructions
    to Claude around it; the text whole when the quote is not found, so a change
    to the delivery's shape loses nothing."""
    quote = COMMENT_QUOTE.search(text)
    if quote is None:
        return text
    fields: dict = {}
    for name, value in COMMENT_FIELD.findall(text[: quote.start()] + text[quote.end() :]):
        fields.setdefault(name, value.strip())
    head = f"{ARTIFACT_COMMENT}] {fields.get('Artifact', '?')} · thread {fields.get('Comment thread', '?')}"
    anchor = fields.get("Selected text") or fields.get("Location")
    if anchor:
        element = fields.get("Element")
        head += f"\nOn: {anchor}" + (f" ({element})" if element else "")
    body = "\n".join(re.sub(r"^> ?", "", line) for line in quote.group(2).splitlines())
    return f"{head}\n\n{body}"


def artifact_comment(record: dict) -> Optional[Tuple[str, str]]:
    """A comment sent to Claude from an artifact, condensed, with its timestamp,
    or None. Sent mid-turn it is an operator's message like any other; a `user`
    record of no human origin carrying the same heading is read as one too, the
    shape a comment sent between turns may take. The heading is what tells it
    from a typed prompt, a tool result or a hook's context."""
    asked = operator_message(record)
    if asked is not None:
        content, timestamp = asked
    elif record.get("type") == "user" and not record.get("isMeta"):
        content = message_content(record)
        timestamp = str(record.get("timestamp") or "")
    else:
        return None
    text = prompt_text(content).strip()
    if not text.startswith(ARTIFACT_COMMENT):
        return None
    return condense_comment(text), timestamp
