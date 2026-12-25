"""What a session's row had counted when its transcript was cut, kept in the row
beside the totals it is part of. `lib/resumed.py` carries when and why."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from lib.billed import Telemetry, parse_telemetry
from lib.shape import ShapeError, read_list, read_object, read_string, required
from lib.tally import Tally, parse_tallies, parse_tally


@dataclass
class Earlier:
    """Only what cannot be told apart again once it is summed into the row; the
    rest of the row either splits at `through` or merges the same way twice."""

    # The last response these figures count: the transcript is priced past it.
    through: str
    total: Tally
    own_turns: Tally
    subagents: Tally
    by_rate: Dict[str, Tally]
    warnings: List[str]
    telemetry: Optional[Telemetry] = None


def parse_earlier(obj: Any, where: str) -> Optional[Earlier]:
    if obj is None:
        return None
    if not isinstance(obj, dict):
        raise ShapeError(f"{where}: not an object")
    return Earlier(
        through=required(read_string, obj, "through", where),
        total=parse_tally(obj.get("total"), f"{where} total"),
        own_turns=parse_tally(obj.get("ownTurns"), f"{where} ownTurns"),
        subagents=parse_tally(obj.get("subagents"), f"{where} subagents"),
        by_rate=parse_tallies(required(read_object, obj, "byRate", where), f"{where} byRate"),
        warnings=read_list(obj, "warnings", where, str),
        telemetry=parse_telemetry(obj.get("telemetry"), f"{where} telemetry"),
    )
