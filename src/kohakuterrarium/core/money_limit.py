"""What a money limit says, and what a creature knows of the money of its team."""

import math
from collections.abc import Iterable
from typing import Any, Protocol

from kohakuterrarium.core.budget import BudgetAxis
from kohakuterrarium.modules.plugin.calls import StopTurn

REACHED = "cost_reached"
REACHED_BY_TEAM = "cost_reached_team"
# How many of those who spent the most are named.
_NAMED = 3


class TeamMoney(Protocol):
    """The creatures below one creature and the limits above it; ``Agent.team_money``."""

    async def costs(self) -> list[tuple[str, dict[str, float]]]:
        """The name of each creature below it and what it cost, as in ``llm.cost``."""

    async def stopped(self) -> StopTurn | None:
        """The end of its turn when a limit above it is reached."""

    def allow_above(self) -> bool:
        """Raise the limit above that holds it; whether one does."""

    def held_by(self) -> str:
        """The name of the creature above whose limit ended its last turn, else empty."""

    def release(self) -> bool:
        """Have those below go on that its limit held; whether it held any."""


def dollars(amount: float) -> str:
    """``5.00``, and ``0.0042`` for what is less than ten cents."""
    whole = amount == 0 or amount >= 0.1
    return f"{amount:.2f}" if whole else f"{amount:.4f}"


def who_spent(paid: Iterable[tuple[str, float]]) -> str:
    """``porter $1.20, scout x3 $0.80, +2 $0.10``: names and dollars, the most first.

    Creatures of one name are taken together, and the last part is all the others.
    """
    by_name: dict[str, list[float]] = {}
    for name, amount in paid:
        if amount > 0:
            by_name.setdefault(name, []).append(amount)
    rows = sorted(by_name.items(), key=lambda row: -sum(row[1]))
    parts = [
        f"{name}{f' x{len(each)}' if len(each) > 1 else ''} ${dollars(sum(each))}"
        for name, each in rows[:_NAMED]
    ]
    if others := [amount for _name, each in rows[_NAMED:] for amount in each]:
        parts.append(f"+{len(others)} ${dollars(sum(others))}")
    return ", ".join(parts)


def next_step(used: float, reached: float, step: float) -> float:
    """What is added to a limit that is ``reached``: as often ``step`` as it takes."""
    return step * (math.floor(max(0.0, used - reached) / step) + 1)


def reached(
    axis: BudgetAxis, step: float, team: float = 0.0, who: str = ""
) -> StopTurn:
    """The end of a turn whose money is used up; ``step`` is the limit as it was set.

    ``team`` is the part that the creatures below it used, and ``who`` names them.
    """
    limit, used = dollars(axis.hard), dollars(axis.used)
    more = dollars(next_step(axis.used, axis.hard, step))
    parts: dict[str, Any] = {"code": REACHED, "limit": limit, "used": used}
    said = "sub-agents included"
    if team > 0:
        own, below = dollars(axis.used - team), dollars(team)
        parts |= {"code": REACHED_BY_TEAM, "own": own, "team": below, "who": who}
        said = f"${own} by itself and ${below} by the creatures it spawned ({who})"
    return StopTurn(
        f"the money limit of ${limit} is reached: ${used} used, {said}",
        parts={**parts, "more": more},
    )


__all__ = [
    "REACHED",
    "REACHED_BY_TEAM",
    "TeamMoney",
    "dollars",
    "next_step",
    "reached",
    "who_spent",
]
