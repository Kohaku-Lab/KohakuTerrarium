"""What a Gem uses in a month: a guess before it lives, then by what it has used.

Pure functions. Amounts are in tokens, money in US dollars.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

MONTH_DAYS = 30
# From here on what it used says more than the guess.
ENOUGH_WAKES, ENOUGH_DAYS = 5, 2
_MILLION = 1_000_000


@dataclass(frozen=True)
class Use:
    """Tokens, by what a model asks for them."""

    fresh: float = 0
    cached: float = 0
    out: float = 0

    def __add__(self, other: "Use") -> "Use":
        return Use(
            self.fresh + other.fresh, self.cached + other.cached, self.out + other.out
        )

    def __mul__(self, times: float) -> "Use":
        return Use(self.fresh * times, self.cached * times, self.out * times)

    @property
    def tokens(self) -> float:
        return self.fresh + self.cached + self.out

    def cost(self, price: Mapping[str, float | None]) -> float:
        """Dollars by a ``price`` per million tokens, as ``model_price`` gives it."""

        def rate(name: str) -> float:
            value = price.get(name)
            return price["input"] if value is None else value

        paid = self.fresh * rate("cache_write") + self.cached * rate("cached")
        return (paid + self.out * rate("output")) / _MILLION


def _turn(*, start: int, calls: int, read: int, out: int) -> Use:
    """A turn after a pause: its conversation and what it reads once anew, then cached."""
    return Use(start + read, calls * (start + read / 2), out)


# A wake that finds nothing, one with something to do, and a session it starts.
_LOOK = _turn(start=30_000, calls=1, read=2_000, out=300)
_WORK = _turn(start=30_000, calls=6, read=8_000, out=2_200)
_JOB = _turn(start=15_000, calls=40, read=70_000, out=15_000)
# How many of each a day has.
_DAYS = {
    "patrol": (3, 1, 0.05),
    "day": (2, 1, 0.1),
    "steady": (2, 4, 0.5),
}


def guess(rhythm: str) -> Use:
    """What a month of ``rhythm`` uses, of a Gem that nothing is known of."""
    look, work, job = _DAYS[rhythm]
    return (_LOOK * look + _WORK * work + _JOB * job) * MONTH_DAYS


def guessed(price: Mapping[str, float | None] | None) -> dict[str, dict[str, Any]]:
    """By rhythm, the ``tokens`` and ``usd`` of a month; None without a ``price``."""
    return {
        rhythm: said(guess(rhythm).tokens, guess(rhythm).cost(price) if price else None)
        for rhythm in _DAYS
    }


def measured(
    rhythm: str, tokens: float, usd: float | None, days: float
) -> dict[str, dict[str, Any]]:
    """The same from what a Gem used in ``days`` of ``rhythm``.

    The other rhythms are to it as in the guess.
    """
    month, own = MONTH_DAYS / days, guess(rhythm).tokens
    ratios = {name: month * guess(name).tokens / own for name in _DAYS}
    return {
        name: said(tokens * ratio, None if usd is None else usd * ratio)
        for name, ratio in ratios.items()
    }


def said(tokens: float, usd: float | None) -> dict[str, Any]:
    """Both as one says them of something that is only about right."""
    return {
        "tokens": int(_roughly(tokens)),
        "usd": None if usd is None else _money(usd),
    }


def _roughly(value: float) -> float:
    return float(f"{value:.2g}")


def _money(usd: float) -> str:
    """``12``, ``4.3``, ``0.08``."""
    if usd >= 10:
        return f"{_roughly(usd):.0f}"
    return f"{usd:.1f}" if usd >= 1 else f"{max(usd, 0.01):.2f}"


__all__ = [
    "ENOUGH_DAYS",
    "ENOUGH_WAKES",
    "MONTH_DAYS",
    "Use",
    "guess",
    "guessed",
    "measured",
]
