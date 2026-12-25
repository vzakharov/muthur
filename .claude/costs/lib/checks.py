"""What the report says against its own figures: the rows an older price table
priced, those that lost part of what they counted, and those that fall short of
what Claude Code itself counted the session at."""

from __future__ import annotations

from typing import List, Mapping, Sequence

from lib.figures import count, usd
from lib.resumed import lost_by
from lib.rows import SessionCost

# The tolerance for what Claude Code counts and no row can — the background
# Haiku calls and each compact's own request, neither of which reaches the
# transcript as a response. Both ran to a fraction of a percent on every session
# measured. Reading a subagent's file short of its spend, the failure this check
# was added for, ran to seven.
SHORTFALL = 0.02


def checks(rows: Sequence[SessionCost], as_of: str, versions: Mapping[str, Sequence[SessionCost]]) -> List[str]:
    """One line per finding. `as_of` is the price table's date, and `versions`
    what the ledger's history holds of each session's row — empty where the
    rows come from repositories whose history is not at hand."""
    lines = []
    stale = sum(1 for row in rows if row.prices_as_of != as_of)
    if stale:
        lines.append(
            f"{count(stale, 'row')} priced under an older table; their transcripts are"
            " gone, so the figures stand as billed at the time"
        )

    for row in rows:
        lost = lost_by(row, versions.get(row.session_id, ()))
        if lost is not None:
            lines.append(
                f"{row.session_id}: priced at {usd(row.total.cost_usd)}, without some of the"
                f" {usd(lost.total.cost_usd)} its row once counted — it was priced from a cut transcript"
            )

    # One way only, and that is what makes it sound: Claude Code's figure is read
    # out of the transcript the row was priced from, so it was written at or
    # before the row was. Higher than the row means the row missed something;
    # lower means only that the session kept going, as every row's last turn does.
    for row in rows:
        floor = row.claude_code_total_usd
        if floor is not None and row.total.cost_usd < floor * (1 - SHORTFALL):
            lines.append(
                f"{row.session_id}: priced at {usd(row.total.cost_usd)}, but Claude Code"
                f" had already counted {usd(floor)} — the row is missing a source"
            )

    unchecked = sum(1 for row in rows if row.claude_code_total_usd is None)
    if unchecked:
        lines.append(f"{count(unchecked, 'row')} with no Claude Code total to check against")
    return lines
