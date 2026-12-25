"""A session's row: its shape, and its file on disk — written by the pricing run,
and reshaped by the report."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple, TypeVar

from lib.billed import Telemetry, parse_telemetry
from lib.earlier import Earlier, parse_earlier
from lib.estimate_model import Estimate, parse_estimate, split_comment
from lib.orientation import Compaction, Phase, parse_compaction, parse_phase
from lib.shape import ShapeError, read_list, read_number, read_string, required, to_json
from lib.tally import Tally, parse_tally, read_tallies

ROOT = Path(__file__).resolve().parents[3]
SESSIONS = ROOT / ".claude" / "costs" / "sessions"

T = TypeVar("T")


@dataclass
class SessionCost:
    session_id: str
    branch: Optional[str]
    cwd: Optional[str]
    opening_prompt: Optional[str]
    prs: List[int]
    # The URL a person opens the session at — a different id from the
    # transcript's own, present only in a remote session.
    url: Optional[str]
    # The operator's GitHub handle, lowercased and without the `@`; null when
    # no person was resolved behind the session's token.
    operator: Optional[str]
    first_response_at: Optional[str]
    last_response_at: Optional[str]
    prices_as_of: str
    # What Claude Code itself had counted the session at, off the `cost-state`
    # records it writes into the transcript. Written into the same file partway
    # through, it is a floor rather than a rival total: `report.py` flags a row
    # that came out *under* it.
    claude_code_total_usd: Optional[float]
    # `ownTurns + subagents`, plus `telemetry.unseen` where there were events.
    total: Tally
    own_turns: Tally
    subagents: Tally
    by_rate: Dict[str, Tally]
    warnings: List[str]
    # Null on a row written before orientation was measured, and on a session
    # with no priced response to measure it over.
    orientation: Optional[Phase] = None
    compactions: List[Compaction] = field(default_factory=list)
    # Null where the session left no events to read.
    telemetry: Optional[Telemetry] = None
    # Null until the session sets one.
    estimate: Optional[Estimate] = None
    # The part of the figures above counted before the session's transcript was
    # cut; null on a row whose transcript never was.
    earlier: Optional[Earlier] = None


def parse_session_cost(text: str, where: str = "row") -> SessionCost:
    """Rows are read back in a later process, so they are parsed rather than
    trusted. A field some ledger's rows predate defaults when absent, so an
    older row still parses."""
    row = json.loads(text)
    if not isinstance(row, dict):
        raise ShapeError(f"{where}: not an object")
    return SessionCost(
        session_id=required(read_string, row, "sessionId", where),
        branch=read_string(row, "branch", where),
        cwd=read_string(row, "cwd", where),
        opening_prompt=read_string(row, "openingPrompt", where),
        prs=read_list(row, "prs", where, int),
        url=read_string(row, "url", where),
        operator=read_string(row, "operator", where),
        first_response_at=read_string(row, "firstResponseAt", where),
        last_response_at=read_string(row, "lastResponseAt", where),
        prices_as_of=required(read_string, row, "pricesAsOf", where),
        claude_code_total_usd=read_number(row, "claudeCodeTotalUsd", where),
        total=parse_tally(row.get("total"), f"{where} total"),
        own_turns=parse_tally(row.get("ownTurns"), f"{where} ownTurns"),
        subagents=parse_tally(row.get("subagents"), f"{where} subagents"),
        by_rate=read_tallies(row, "byRate", where),
        warnings=read_list(row, "warnings", where, str),
        orientation=(
            None
            if row.get("orientation") is None
            else parse_phase(row["orientation"], f"{where} orientation")
        ),
        compactions=[
            parse_compaction(item, f"{where} compactions[{index}]")
            for index, item in enumerate(read_list(row, "compactions", where, dict))
        ],
        telemetry=parse_telemetry(row.get("telemetry"), f"{where} telemetry"),
        estimate=parse_estimate(row.get("estimate"), f"{where} estimate"),
        earlier=parse_earlier(row.get("earlier"), f"{where} earlier"),
    )


def _dumped(obj: Any) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def json_text(value: Any) -> str:
    return _dumped(to_json(value))


def row_text(cost: SessionCost) -> str:
    """A row opens on what the session cost, `total`, then on the two fields
    the agent sets by a command rather than leaving to the transcript: what the
    work was worth, `estimate`, and where finding its bearings ended,
    `orientation`."""
    row = to_json(cost)
    return _dumped(
        {"total": row.pop("total"), "estimate": row.pop("estimate"), "orientation": row.pop("orientation"), **row}
    )


def write_atomic(out: Path, contents: str) -> None:
    """A write cut off halfway leaves the old file rather than half a new one,
    so it is staged and renamed into place — under the repo's own gitignored
    `tmp/`, where a stray staging file is invisible to git and the rename is
    on the same filesystem."""
    staged = ROOT / "tmp" / f"{out.name}.staged"
    staged.parent.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    staged.write_text(contents, encoding="utf-8")
    os.replace(staged, out)


def readable(found: Iterable[Tuple[str, str]], passed_over: Callable[[Exception], None]) -> List[SessionCost]:
    """The rows of each `(where, text)` that parses; `passed_over` is told of
    each that does not."""
    rows = []
    for where, text in found:
        try:
            rows.append(parse_session_cost(text, where))
        except (ShapeError, json.JSONDecodeError) as error:
            passed_over(error)
    return rows


def tree_rows(sessions: Path = SESSIONS) -> List[Path]:
    """Every row under `sessions`, at any depth: `lib/filing.py`'s layout and
    the month-only one alike."""
    return sorted(sessions.rglob("*.json"))


def tree_copies(session_id: str) -> List[Path]:
    return sorted(SESSIONS.rglob(f"{session_id}.json"))


def place_tree_copy(out: Path, text: str, session_id: str) -> None:
    """Write the session's tree copy at `out`, removing every other."""
    stale = [path for path in tree_copies(session_id) if path != out]
    write_atomic(out, text)
    for path in stale:
        path.unlink()


def recency(row: SessionCost) -> Tuple[str, str]:
    """The later of two copies of a row is the one that saw more of the
    session, or, of two that saw the same, the one whose estimate was set later
    — which is how an estimate edited onto a finished session's row wins."""
    return row.last_response_at or "", row.estimate.at if row.estimate is not None else ""


def union(items: Iterable[T], row_of: Callable[[T], SessionCost]) -> List[T]:
    """One item per session id, the latest by `recency`; a tie keeps the first."""
    kept: Dict[str, Tuple[T, SessionCost]] = {}
    for item in items:
        row = row_of(item)
        held = kept.get(row.session_id)
        if held is None or recency(row) > recency(held[1]):
            kept[row.session_id] = (item, row)
    return [item for item, _ in kept.values()]


def pending_estimate_path(session_id: str) -> Path:
    """Where `estimate.py` leaves a running session's estimate for the next row
    write to fold in. Under `tmp/`, so nothing lands in the tree mid-turn for the
    harness's `Stop` check to find."""
    return ROOT / "tmp" / "estimates" / f"{session_id}.json"


def telemetry_path(session_id: str) -> Path:
    """Where `hooks/start-telemetry-receiver.sh`'s receiver writes the session's
    events."""
    return ROOT / "tmp" / "telemetry" / f"{session_id}.jsonl"


def read_pending_estimate(session_id: str) -> Optional[Estimate]:
    path = pending_estimate_path(session_id)
    if not path.exists():
        return None
    return parse_estimate(json.loads(path.read_text(encoding="utf-8")), str(path))


def write_pending_estimate(session_id: str, estimate: Estimate) -> None:
    write_atomic(pending_estimate_path(session_id), json_text(estimate))


def reshape(text: str, where: str) -> Tuple[SessionCost, List[str]]:
    """A row in the current shape, and what bringing it there changed: the keys
    it lost, and an estimate comment `split_comment` moved onto the parts. A
    key is lost from a retired shape and from a newer ledger's alike, this
    parser being the one in force."""
    row = parse_session_cost(text, where)
    changes = [f"dropped {key}" for key in sorted(set(json.loads(text)) - set(to_json(row)))]
    split = split_comment(row.estimate) if row.estimate is not None else None
    if split is not None:
        row.estimate = split
        changes.append("split the estimate's comment onto its parts")
    return row, changes


def read_row(path: Path) -> Tuple[SessionCost, List[str]]:
    """A row in an older shape is rewritten in the current one as it is read.
    That is how a retired shape leaves the ledger — in every repository it runs
    in, on the first report there — with no migration for anyone to remember to
    run."""
    row, changes = reshape(path.read_text(encoding="utf-8"), str(path))
    if changes:
        write_atomic(path, row_text(row))
    return row, changes
