#!/usr/bin/env python3
"""A session resumed in a fresh container, priced from the transcript rebuilt
there. The measure of each row is the one the transcript would have given had
nothing been lost: every figure from before the cut, and the stretch both
containers hold counted once.

Run by path (`python3 .claude/costs/test_resumed.py`), as `scripts/vet.sh`
does, which puts this directory on `sys.path` for `lib` and `hook_clone`.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from hook_clone import RENAMED, ROW, Clone
from lib.billed import parse_events
from lib.resumed import before_cuts, price_session
from lib.rows import SessionCost, parse_session_cost, row_text
from lib.transcript import TranscriptSources
from test_billed import event
from test_pricing import MARK, PRICES, boundary, cost_state, link, prompt, response, step, t


def typed(second: int, text: str) -> str:
    return prompt(text, timestamp=t(second), origin={"kind": "human"})


def own(second: int, *calls: Dict[str, Any], stop: str = "tool_use", request: Optional[str] = None) -> str:
    return step(second, *calls, stop=stop, request=request)


def delegated(second: int, request: Optional[str] = None) -> str:
    return response(id=f"msg_sub_{second}", at=t(second), output=500_000, stop="end_turn", request=request)


def priced(
    lines: Sequence[str],
    copies: Sequence[SessionCost] = (),
    subagents: Sequence[Sequence[str]] = (),
    events: Optional[Sequence[str]] = None,
) -> SessionCost:
    """The row, by way of the text it is written and read back as."""
    cost = price_session(
        TranscriptSources(main="\n".join(lines), subagents=["\n".join(s) for s in subagents], session_id="sess"),
        PRICES,
        "sess",
        copies,
        events=None if events is None else parse_events("\n".join(events), "events"),
    )
    return parse_session_cost(row_text(cost))


# The session up to its last response in the first container, compacted twice.
OPENING = [typed(0, "build the thing"), link(7), own(1, MARK), own(10), boundary(20), own(21)]
KEPT = [boundary(30), own(31), typed(35, "and polish it"), own(40, stop="end_turn")]
SUBAGENTS = [[delegated(12), delegated(13)]]
# What the second container adds.
RESUMED = [typed(50, "go on please"), own(51), own(60, stop="end_turn")]

FIRST = priced([*OPENING, *KEPT], subagents=SUBAGENTS)


class ResumedTest(unittest.TestCase):
    def assertCounts(self, row: SessionCost, uncut: SessionCost) -> None:
        self.assertEqual(replace(row, earlier=None), uncut)


class WithAShortenedTranscript(ResumedTest):
    def test_the_row_counts_both_containers_and_their_overlap_once(self) -> None:
        row = priced([*KEPT, *RESUMED], [FIRST])
        self.assertCounts(row, priced([*OPENING, *KEPT, *RESUMED], subagents=SUBAGENTS))
        assert row.earlier is not None
        self.assertEqual(row.earlier.through, t(40))
        self.assertEqual(row.earlier.total, FIRST.total)

    def test_a_later_run_reprices_the_new_container_s_part_whole(self) -> None:
        second = priced([*KEPT, *RESUMED], [FIRST])
        # The subagent's response is stamped before the last one the row
        # counted, and only written after.
        grown = [*RESUMED, own(70, stop="end_turn")]
        late = [[delegated(55)]]
        row = priced([*KEPT, *grown], [second], late)
        self.assertCounts(row, priced([*OPENING, *KEPT, *grown], subagents=[*SUBAGENTS, *late]))
        self.assertEqual(row.earlier, second.earlier)

    def test_a_run_that_finds_nothing_new_changes_nothing(self) -> None:
        second = priced([*KEPT, *RESUMED], [FIRST])
        self.assertEqual(priced([*KEPT, *RESUMED], [second]), second)
        self.assertCounts(priced(KEPT, [FIRST]), FIRST)

    def test_a_third_container_carries_the_first_two(self) -> None:
        second = priced([*KEPT, *RESUMED], [FIRST], [[delegated(52)]])
        last = [typed(80, "once more"), own(81, stop="end_turn")]
        row = priced([RESUMED[-1], *last], [second])
        self.assertCounts(
            row, priced([*OPENING, *KEPT, *RESUMED, *last], subagents=[*SUBAGENTS, [delegated(52)]])
        )
        assert row.earlier is not None
        self.assertEqual(row.earlier.through, t(60))

    def test_a_transcript_starting_inside_the_last_response_counted_does_not_recount_it(self) -> None:
        answer = [own(40, stop="end_turn"), response(id="msg_40", at=t(42), output=1_000_000, stop="end_turn")]
        first = priced([*OPENING, *KEPT[:-1], *answer], subagents=SUBAGENTS)
        row = priced([answer[-1], *RESUMED], [first])
        self.assertCounts(row, priced([*OPENING, *KEPT[:-1], *answer, *RESUMED], subagents=SUBAGENTS))

    def test_what_claude_code_had_counted_stays_a_floor(self) -> None:
        first = priced([*OPENING, cost_state(40.0), *KEPT], subagents=SUBAGENTS)
        self.assertEqual(priced([*KEPT, *RESUMED, cost_state(3.0)], [first]).claude_code_total_usd, 40.0)

    def test_a_copy_priced_without_the_ledger_s_does_not_hide_it(self) -> None:
        alone = priced([*KEPT, *RESUMED])
        grown = [*KEPT, *RESUMED, own(70, stop="end_turn")]
        for copies in ([alone, FIRST], [FIRST, alone]):
            self.assertCounts(priced(grown, copies), priced([*OPENING, *grown], subagents=SUBAGENTS))


class WithARowCutByAnOlderHook(ResumedTest):
    """An older hook prices the rebuilt transcript alone, whatever the ledger
    holds."""

    CUT = priced([*KEPT, *RESUMED])
    LAST = [typed(80, "once more"), own(81, stop="end_turn")]

    def after(self, lines: Sequence[str], *versions: SessionCost) -> SessionCost:
        return priced(lines, [versions[-1], *before_cuts(versions)])

    def test_the_version_before_the_cut_gives_it_back(self) -> None:
        grown = [*KEPT, *RESUMED, *self.LAST]
        self.assertCounts(self.after(grown, FIRST, self.CUT), priced([*OPENING, *grown], subagents=SUBAGENTS))

    def test_the_cut_row_does_not_hide_it_in_a_third_container(self) -> None:
        kept = [RESUMED[-1], *self.LAST]
        self.assertCounts(
            self.after(kept, FIRST, self.CUT), priced([*OPENING, *KEPT, *kept], subagents=SUBAGENTS)
        )

    def test_a_row_put_back_and_cut_again_is_read_as_put_back(self) -> None:
        put_back = priced([*KEPT, *RESUMED], [FIRST])
        grown = [*RESUMED, *self.LAST]
        again = priced([*KEPT, *grown])
        self.assertEqual(before_cuts([FIRST, self.CUT, put_back, again]), [FIRST, put_back])
        uncut = priced([*OPENING, *KEPT, *grown], subagents=SUBAGENTS)
        for lines in ([*KEPT, *grown], self.LAST):
            self.assertCounts(self.after(lines, FIRST, self.CUT, put_back, again), uncut)

    def test_a_cut_row_counting_no_fewer_is_told_by_its_later_start(self) -> None:
        short = [own(1, MARK), own(10)]
        cut, kept = priced([own(10), own(20), own(30)]), [own(30), own(40)]
        self.assertCounts(self.after(kept, priced(short), cut), priced([*short, *kept]))

    def test_a_cut_row_that_outgrew_the_lost_part_does_not_hide_it(self) -> None:
        lines, new = [*OPENING, *KEPT, *RESUMED], [[delegated(second) for second in (52, 53, 54)]]
        cut, outgrown = priced(lines), priced(lines, subagents=new)
        self.assertCounts(
            priced(lines, [outgrown, *before_cuts([FIRST, cut, outgrown])], new),
            priced(lines, subagents=[*SUBAGENTS, *new]),
        )


class WithOnlyTheMainTranscriptRestored(ResumedTest):
    def test_the_subagents_are_still_counted(self) -> None:
        lines = [*OPENING, *KEPT, *RESUMED]
        self.assertCounts(priced(lines, [FIRST]), priced(lines, subagents=SUBAGENTS))

    def test_a_new_subagent_does_not_stand_in_for_the_lost_ones(self) -> None:
        lines = [*OPENING, *KEPT, *RESUMED]
        new = [[delegated(second) for second in (52, 53, 54)]]
        self.assertCounts(priced(lines, [FIRST], new), priced(lines, subagents=[*SUBAGENTS, *new]))


class WithEvents(ResumedTest):
    """The first container's calls: two the transcript has, each stamped by its
    event after its own record, and a compaction's, which it never recorded."""

    LINES = [own(1, request="req_1"), own(5, request="req_5", stop="end_turn")]
    EVENTS = [event("req_1", second=2), event("req_c", source="compact", second=3, cost=0.5), event("req_5", second=7)]
    NEW = own(20, request="req_20", stop="end_turn")
    NEW_EVENTS = [event("req_20", second=21), event("req_s", source="prompt_suggestion", second=22, cost=0.25)]

    def setUp(self) -> None:
        self.first = priced(self.LINES, events=self.EVENTS)
        self.uncut = priced([*self.LINES, self.NEW], events=[*self.EVENTS, *self.NEW_EVENTS])

    def test_a_fresh_file_adds_to_the_calls_already_counted(self) -> None:
        self.assertCounts(priced([*self.LINES, self.NEW], [self.first], events=self.NEW_EVENTS), self.uncut)

    def test_no_file_loses_none_of_them(self) -> None:
        row = priced([*self.LINES, self.NEW], [self.first])
        self.assertEqual(row.total.cost_usd, self.first.total.cost_usd + 10.0)
        self.assertEqual(row.telemetry, self.first.telemetry)

    def test_a_rebuilt_transcript_s_responses_are_not_unseen_calls(self) -> None:
        # The telemetry file outlived the transcript, whose rebuilt records name
        # no request for its events to match.
        rebuilt = [own(1), own(5, stop="end_turn"), self.NEW]
        row = priced(rebuilt, [self.first], events=[*self.EVENTS, *self.NEW_EVENTS])
        self.assertCounts(row, self.uncut)

    def test_a_response_the_first_container_never_counted_is_not_an_unseen_call_too(self) -> None:
        # Answered after the last row, so only its usage says whose event it is.
        def late(request: Optional[str] = None) -> str:
            return response(id="msg_9", at=t(9), input=3, read=700, output=1_000_000, stop="end_turn", request=request)

        events = [*self.EVENTS, event("req_9", second=10, read=700)]
        row = priced([own(1), own(5, stop="end_turn"), late()], [self.first], events=events)
        self.assertCounts(row, priced([*self.LINES, late("req_9")], events=events))


class WithTheSameTranscriptGrown(unittest.TestCase):
    def test_the_row_carries_nothing(self) -> None:
        lines = [*OPENING, *KEPT, *RESUMED]
        row = priced(lines, [FIRST], SUBAGENTS)
        self.assertEqual(row, priced(lines, subagents=SUBAGENTS))
        self.assertIsNone(row.earlier)
        self.assertEqual(before_cuts([FIRST, row]), [])


class ThroughTheStopHook(unittest.TestCase):
    def setUp(self) -> None:
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        self.clone = Clone(Path(base.name))

    def stop(self) -> None:
        result = self.clone.stop()
        self.assertEqual((result.returncode, result.stderr), (0, ""))

    def subjects(self) -> List[str]:
        return self.clone.origin_git("log", "--reverse", "--format=%s", "cost-ledger").splitlines()

    def test_the_ledger_s_row_keeps_growing_across_containers(self) -> None:
        self.clone.respond(at="2026-03-04T06:00:00.000Z")
        self.clone.respond(at="2026-03-04T07:00:00.000Z")
        self.stop()
        self.clone.resume(keeping=1)
        self.clone.respond(at="2026-03-05T06:00:00.000Z")
        self.stop()
        self.clone.respond(at="2026-03-05T07:00:00.000Z")
        self.stop()
        row = json.loads(self.clone.origin_git("show", f"cost-ledger:{ROW}"))
        self.assertEqual(row["total"]["responses"], 5)
        self.assertEqual(row["firstResponseAt"], "2026-03-04T05:06:07.000Z")
        self.assertEqual(
            self.subjects()[1:],
            [f"chore: session cost +0.01 USD, total {total} USD" for total in ("0.04", "0.05")],
        )

    def test_a_row_cut_on_the_ledger_is_put_back(self) -> None:
        self.clone.respond(at="2026-03-04T06:00:00.000Z")
        self.stop()
        self.clone.resume(keeping=1)
        cut = self.clone.root / "tmp" / "cut.json"
        cut.parent.mkdir()
        self.clone.cost("--out", str(cut))
        self.clone.git("fetch", "-q", "origin", "cost-ledger")
        # Filed elsewhere, as a branch renamed since would have it.
        built = self.clone.ledger_commit(
            self.clone.git("rev-parse", "FETCH_HEAD"), {ROW: None, RENAMED: cut.read_text()}, "cut"
        )
        self.clone.git("push", "-q", "origin", f"{built}:refs/heads/cost-ledger")
        self.clone.respond(at="2026-03-05T06:00:00.000Z")
        self.stop()
        row = json.loads(self.clone.origin_git("show", f"cost-ledger:{ROW}"))
        self.assertEqual((row["total"]["responses"], row["earlier"]["total"]["responses"]), (3, 2))


if __name__ == "__main__":
    unittest.main()
