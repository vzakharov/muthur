#!/usr/bin/env python3
"""What the report says against its own figures, over rows written out. Each
finding is a figure that looks as good as any other in a total, so what is
protected is that it is said, and that a sound row says nothing.

Run by path (`python3 .claude/costs/test_checks.py`), as `scripts/vet.sh` does,
which puts this directory on `sys.path` for `lib`.
"""

from __future__ import annotations

import unittest
from dataclasses import replace
from typing import List

from lib.checks import checks
from lib.rows import SessionCost
from lib.tally import Tally
from test_totals import ROW

AS_OF = ROW.prices_as_of


def counting(responses: int, cost_usd: float, **fields: str) -> SessionCost:
    spent = Tally(responses=responses, cost_usd=cost_usd)
    return replace(ROW, total=spent, own_turns=spent, claude_code_total_usd=cost_usd, **fields)


def found(row: SessionCost, *versions: SessionCost) -> List[str]:
    return checks([row], AS_OF, {row.session_id: versions})


class ARowThatLostPartOfWhatItCounted(unittest.TestCase):
    CUT = counting(2, 8.03)

    def test_is_named_with_both_totals(self) -> None:
        self.assertEqual(
            found(self.CUT, counting(4, 200), counting(5, 329.62), self.CUT),
            [
                "sess: priced at $8.03, without some of the $329.62 its row once counted"
                " — it was priced from a cut transcript"
            ],
        )

    def test_is_named_once_it_has_outgrown_the_lost_part(self) -> None:
        outgrown = counting(9, 400, first_response_at="2026-03-05T05:06:07.000Z")
        [line] = found(outgrown, counting(5, 329.62), self.CUT, outgrown)
        self.assertIn("priced at $400.00, without some of the $329.62", line)

    def test_is_not_named_once_it_is_put_back(self) -> None:
        whole = counting(6, 337)
        self.assertEqual(found(whole, counting(5, 329.62), self.CUT, whole), [])

    def test_goes_unnamed_where_the_history_is_not_at_hand(self) -> None:
        self.assertEqual(checks([self.CUT], AS_OF, {}), [])


class ARowHeldAgainstTheTableAndClaudeCode(unittest.TestCase):
    def test_an_older_table_is_counted(self) -> None:
        old = counting(1, 1, prices_as_of="2025-12-01")
        [line] = checks([counting(1, 1), old, old], AS_OF, {})
        self.assertIn("2 rows priced under an older table", line)

    def test_a_row_under_what_claude_code_counted_is_named_past_the_tolerance(self) -> None:
        self.assertEqual(found(replace(counting(1, 96), claude_code_total_usd=100)), [])
        [line] = found(replace(counting(1, 93), claude_code_total_usd=100))
        self.assertIn("sess: priced at $93.00, but Claude Code had already counted $100.00", line)

    def test_a_row_with_nothing_to_check_against_is_counted(self) -> None:
        self.assertEqual(found(ROW), ["1 row with no Claude Code total to check against"])


if __name__ == "__main__":
    unittest.main()
