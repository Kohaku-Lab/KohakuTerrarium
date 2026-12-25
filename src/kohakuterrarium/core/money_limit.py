"""What a money limit says, and what a creature knows of the money of its team."""

import math
from typing import Any, Protocol

from kohakuterrarium.core.budget import BudgetAxis
from kohakuterrarium.modules.plugin.calls import StopTurn

REACHED = "cost_reached"
REACHED_BY_TEAM = "cost_reached_team"


class TeamMoney(Protocol):
    """The creatures below one creature and the limits above it; ``Agent.team_money``."""

    async def cost(self) -> dict[str, float]:
        """What the creatures below it cost, in the shape of ``llm.cost``."""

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


def next_step(used: float, reached: float, step: float) -> float:
    """What is added to a limit that is ``reached``: as often ``step`` as it takes."""
    return step * (math.floor(max(0.0, used - reached) / step) + 1)


def reached(axis: BudgetAxis, step: float, team: float = 0.0) -> StopTurn:
    """The end of a turn whose money is used up; ``step`` is the limit as it was set.

    ``team`` is the part that the creatures below it used.
    """
    limit, used = dollars(axis.hard), dollars(axis.used)
    more = dollars(next_step(axis.used, axis.hard, step))
    parts: dict[str, Any] = {"code": REACHED, "limit": limit, "used": used}
    said = "sub-agents included"
    if team > 0:
        own, below = dollars(axis.used - team), dollars(team)
        parts |= {"code": REACHED_BY_TEAM, "own": own, "team": below}
        said = f"${own} by itself and ${below} by the creatures it spawned"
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
]
