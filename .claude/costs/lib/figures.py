"""How the ledger's scripts write an amount and a count."""

from __future__ import annotations


def usd(amount: float) -> str:
    return f"${amount:.2f}"


def count(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"
