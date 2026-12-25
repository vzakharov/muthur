"""Prices a session whose transcript may no longer hold all it spent, as the one
rebuilt in a new container does not (`.claude/costs/CLAUDE.md` § "Reading a
transcript").

What the session's row had counted before the cut is carried in the row's
`earlier`, and the transcript is priced past the last response that includes, so
the stretch both hold counts once. A branch without this module replaces the row
with one priced from the cut transcript alone, so the row's older versions on
the ledger are read too.

A recount tells a cut transcript from one that has only grown: priced up to the
last response the row counted, the grown one holds at least what the row does,
so one that comes out short was cut."""

from __future__ import annotations

from dataclasses import replace
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from lib.billed import Event, Telemetry
from lib.earlier import Earlier
from lib.prices import PriceTable
from lib.pricing import summarise_transcript
from lib.rows import SessionCost
from lib.tally import added
from lib.transcript import Span, TranscriptSources

# The session priced past an `Earlier`, up to a row's last response, either
# open where None.
Priced = Callable[[Optional[Earlier], Optional[SessionCost]], SessionCost]


def _events_in(
    events: Mapping[str, Event], earlier: Optional[Earlier], until: Optional[SessionCost]
) -> Dict[str, Event]:
    """Cut by the events' own clock where the row kept it (`Telemetry.last_at`)."""
    after = None if earlier is None else (earlier.telemetry and earlier.telemetry.last_at) or earlier.through
    span = Span(after, until.telemetry.last_at if until is not None and until.telemetry is not None else None)
    return {key: event for key, event in events.items() if span.holds(event.at)}


def _whole(row: SessionCost, through: str) -> Earlier:
    """All of `row`'s figures, the ones it carried itself included."""
    return Earlier(
        through=through,
        total=row.total,
        own_turns=row.own_turns,
        subagents=row.subagents,
        by_rate=row.by_rate,
        warnings=row.warnings,
        telemetry=row.telemetry,
    )


def _counts(figures: "SessionCost | Earlier") -> Tuple[int, ...]:
    """What only grows in a transcript that was not cut. `matched` is among them
    because a rebuilt transcript can leave a response without its event, which
    would then count again as an unseen call."""
    telemetry = figures.telemetry
    return (
        figures.own_turns.responses,
        figures.subagents.responses,
        telemetry.events if telemetry is not None else 0,
        telemetry.matched if telemetry is not None else 0,
    )


def _lacks(row: SessionCost, before: SessionCost) -> bool:
    """Whether `row` misses something that `before`, which reaches no further,
    counted: it was priced from a cut transcript. Its start is compared too,
    since such a row can grow past the counts it lost."""
    started_later = before.first_response_at is not None and (row.first_response_at or "") > before.first_response_at
    return started_later or any(n < was for n, was in zip(_counts(row), _counts(before)))


def before_cuts(versions: Sequence[SessionCost]) -> List[SessionCost]:
    """Of a row's versions, oldest first, each whose successor lost some of it.
    The others say nothing their successor does not, and every copy
    `price_session` is given can cost it another pass over the transcript."""
    return [before for before, row in zip(versions, versions[1:]) if _lacks(row, before)]


def lost_by(row: SessionCost, versions: Iterable[SessionCost]) -> Optional[SessionCost]:
    """Of a row's older versions, the largest that counted something `row` does
    not; None where `row` holds all of each."""
    return max((v for v in versions if _lacks(row, v)), key=lambda v: v.total.cost_usd, default=None)


def _uncut(copies: Sequence[SessionCost]) -> List[SessionCost]:
    """The copies that hold all an earlier one does, the latest first."""
    held: List[SessionCost] = []
    # Of two that reach as far, the one counting more comes first, for the other
    # to be held against.
    for row in sorted(copies, key=lambda row: (row.last_response_at or "", -row.total.responses)):
        if not any(_lacks(row, before) for before in held):
            held.append(row)
    return held[::-1]


def _still_holds(priced: Priced, row: SessionCost) -> bool:
    now = _counts(priced(row.earlier, row))
    carried = _counts(row.earlier) if row.earlier is not None else (0,) * len(now)
    return all(n + c >= was for n, c, was in zip(now, carried, _counts(row)))


def _carried(copies: Sequence[SessionCost], priced: Priced) -> Optional[Tuple[Earlier, SessionCost]]:
    """What the row has to carry, and the copy it comes from: the latest-reaching
    of what each copy already carries or, where the transcript was cut since,
    all it counted. Every uncut copy is asked, since what the latest counted
    after a cut can make up in number for what it lost."""
    found: Optional[Tuple[Earlier, SessionCost]] = None
    for row in _uncut(copies):
        last = row.last_response_at
        if last is None or (found is not None and last <= found[0].through):
            continue
        earlier = row.earlier if _still_holds(priced, row) else _whole(row, last)
        if earlier is not None and (found is None or earlier.through > found[0].through):
            found = earlier, row
    return found


def _joined(earlier: Earlier, row: SessionCost, now: SessionCost) -> SessionCost:
    """`now`, priced past `earlier`, with it added back. `row` is the copy
    `earlier` comes from, which alone still says how the session began."""
    floors = [usd for usd in (row.claude_code_total_usd, now.claude_code_total_usd) if usd is not None]
    before, since = earlier.telemetry, now.telemetry
    return replace(
        now,
        branch=now.branch or row.branch,
        cwd=now.cwd or row.cwd,
        opening_prompt=row.opening_prompt or now.opening_prompt,
        prs=sorted({*row.prs, *now.prs}),
        url=row.url or now.url,
        operator=row.operator or now.operator,
        first_response_at=row.first_response_at,
        last_response_at=now.last_response_at or earlier.through,
        # The oldest table any part was priced under: `now` alone names today's.
        prices_as_of=min(row.prices_as_of, now.prices_as_of),
        claude_code_total_usd=max(floors, default=None),
        total=earlier.total + now.total,
        own_turns=earlier.own_turns + now.own_turns,
        subagents=earlier.subagents + now.subagents,
        by_rate=added(earlier.by_rate, now.by_rate),
        warnings=[*earlier.warnings, *now.warnings],
        orientation=row.orientation,
        compactions=[*(c for c in row.compactions if c.at <= earlier.through), *now.compactions],
        telemetry=before + since if before is not None and since is not None else before or since,
        earlier=earlier,
    )


def price_session(
    sources: TranscriptSources,
    prices: PriceTable,
    session_id: str,
    copies: Sequence[SessionCost],
    at_stop: bool = False,
    events: Optional[Mapping[str, Event]] = None,
) -> SessionCost:
    """The session's row: its transcript priced, with what `copies` counted
    before a cut added back. They are the row as already written: one from each
    place that holds it, and `before_cuts` of its older versions."""

    def priced(earlier: Optional[Earlier], until: Optional[SessionCost]) -> SessionCost:
        return summarise_transcript(
            sources,
            prices,
            session_id,
            at_stop=at_stop and until is None,
            events=None if events is None else _events_in(events, earlier, until),
            span=Span(
                None if earlier is None else earlier.through, None if until is None else until.last_response_at
            ),
        )

    carried = _carried(copies, priced)
    if carried is None:
        return priced(None, None)
    earlier, row = carried
    return _joined(earlier, row, priced(earlier, None))
