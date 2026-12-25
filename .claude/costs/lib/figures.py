"""How the ledger's scripts write an amount and a count."""

from __future__ import annotations

from typing import Optional


def usd(amount: float) -> str:
    return f"${amount:.2f}"


def count(n: int, noun: str, plural: Optional[str] = None) -> str:
    return f"{n} {noun if n == 1 else plural or noun + 's'}"
