"""Claude Code's `api_request` events beside the transcript: one per API call,
the calls the transcript never records included.

`hooks/telemetry_receiver.py` writes them, and this reads them back for the
pricing scan to join to its responses. `.claude/costs/CLAUDE.md` § "Telemetry"
carries what the events add and what they cannot.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from lib.shape import (
    ShapeError,
    json_lines,
    read_count,
    read_number,
    read_object,
    read_string,
    required,
)
from lib.tally import Tally, added, parse_tallies

# The compaction's own request, as Claude Code tags it.
COMPACT = "compact"

# Beyond this, the table and the events disagree about the same responses, so
# one of them is wrong about a rate.
AGREEMENT = 0.01

# The events name the default speed `normal`; the rate table, `standard`.
SPEED_NAMES = {"normal": "standard"}


@dataclass(frozen=True)
class Event:
    request_id: str
    model: str
    speed: str
    query_source: str
    at: str
    tokens: Tally


def events_at(path: Path) -> Optional[Dict[str, Event]]:
    """`None` where the session has no telemetry file, to be priced from its
    transcript alone."""
    if not path.exists():
        return None
    return parse_events(path.read_text(encoding="utf-8"), str(path))


def parse_events(text: str, where: str) -> Dict[str, Event]:
    """By request id. The exporter may send a batch twice when a delivery is
    retried, so a repeated id is one call, kept once."""
    events: Dict[str, Event] = {}
    for at, _, record in json_lines(text, where):
        if not isinstance(record, dict):
            raise ShapeError(f"{at}: not an object")
        request_id = required(read_string, record, "request_id", at)
        if request_id in events:
            continue
        speed = read_string(record, "speed", at) or "normal"
        events[request_id] = Event(
            request_id=request_id,
            model=required(read_string, record, "model", at),
            speed=SPEED_NAMES.get(speed, speed),
            query_source=read_string(record, "query_source", at) or "unknown",
            at=required(read_string, record, "timestamp", at),
            tokens=Tally(
                input_tokens=required(read_count, record, "input_tokens", at),
                # An event does not split its cache write by TTL, so all of it
                # is filed as the 5-minute kind; the dollars are the event's.
                cache_write_5m_tokens=read_count(record, "cache_creation_tokens", at) or 0,
                cache_read_tokens=read_count(record, "cache_read_tokens", at) or 0,
                output_tokens=required(read_count, record, "output_tokens", at),
                responses=1,
                cost_usd=required(read_number, record, "cost_usd", at),
            ),
        )
    return events


def _usage(model: str, tokens: Tally) -> Tuple[object, ...]:
    writes = tokens.cache_write_5m_tokens + tokens.cache_write_1h_tokens
    return model, tokens.input_tokens, writes, tokens.cache_read_tokens, tokens.output_tokens


class Calls:
    """The events, each found by the response it billed."""

    def __init__(self, events: Mapping[str, Event]) -> None:
        self.events = events
        self._by_usage = {_usage(event.model, event.tokens): event for event in events.values()}

    def of(self, request_id: Optional[str], model: str, tokens: Tally) -> Optional[Event]:
        """By its usage where the response names no request, as in a rebuilt
        transcript: two calls rarely read the same number of cached tokens."""
        if request_id is not None:
            return self.events.get(request_id)
        return self._by_usage.get(_usage(model, tokens))


@dataclass
class Telemetry:
    """What the session's events added to its row: the calls no transcript
    recorded, by `query_source`, and the matched responses priced both ways."""

    events: int
    matched: int
    matched_table_usd: float
    matched_event_usd: float
    unseen: Dict[str, Tally] = field(default_factory=dict)
    # The latest event counted. An event is stamped when its call ends, later
    # than its response's first record, so the row's `lastResponseAt` does not
    # say which events the row has. Null on a row written before it was kept.
    last_at: Optional[str] = None

    def __add__(self, other: Telemetry) -> Telemetry:
        return Telemetry(
            events=self.events + other.events,
            matched=self.matched + other.matched,
            matched_table_usd=self.matched_table_usd + other.matched_table_usd,
            matched_event_usd=self.matched_event_usd + other.matched_event_usd,
            unseen=added(self.unseen, other.unseen),
            last_at=max(self.last_at or "", other.last_at or "") or None,
        )


def parse_telemetry(obj: Any, where: str) -> Optional[Telemetry]:
    if obj is None:
        return None
    if not isinstance(obj, dict):
        raise ShapeError(f"{where}: not an object")
    return Telemetry(
        events=required(read_count, obj, "events", where),
        matched=required(read_count, obj, "matched", where),
        matched_table_usd=required(read_number, obj, "matchedTableUsd", where),
        matched_event_usd=required(read_number, obj, "matchedEventUsd", where),
        unseen=parse_tallies(required(read_object, obj, "unseen", where), f"{where} unseen"),
        last_at=read_string(obj, "lastAt", where),
    )


def _instant(stamp: str) -> datetime:
    # `fromisoformat` takes a trailing `Z` only from Python 3.11.
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def compaction_costs(unseen: Sequence[Event], boundaries: Sequence[str]) -> List[Optional[float]]:
    """Each boundary's compaction call, priced: the `compact`-tagged call
    nearest it in time. A boundary no tagged call lands nearest stays null."""
    costs: List[Optional[float]] = [None for _ in boundaries]
    if not boundaries:
        return costs
    instants = [_instant(b) for b in boundaries]
    for event in unseen:
        if event.query_source != COMPACT:
            continue
        when = _instant(event.at)
        nearest = min(range(len(instants)), key=lambda i: abs(instants[i] - when))
        costs[nearest] = (costs[nearest] or 0.0) + event.tokens.cost_usd
    return costs


def disagreement(telemetry: Telemetry) -> Optional[str]:
    table, billed = telemetry.matched_table_usd, telemetry.matched_event_usd
    if billed == 0 or abs(table - billed) <= AGREEMENT * billed:
        return None
    return (
        f"prices.json priced the {telemetry.matched} responses the events also"
        f" priced at ${table:.4f}, against the events' ${billed:.4f}: a rate in"
        " the table is likely out of date"
    )
