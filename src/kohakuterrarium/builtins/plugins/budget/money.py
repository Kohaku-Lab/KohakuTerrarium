"""What the budget says of money, and what it cannot count."""

import math
from collections.abc import Iterable
from typing import Any

from kohakuterrarium.core.budget import BudgetAxis, dollars
from kohakuterrarium.llm.cost import provider_of, uncounted_by
from kohakuterrarium.llm.profiles.backend_registry import package_backends
from kohakuterrarium.llm.profiles.resolve import get_default_model, get_profile
from kohakuterrarium.modules.plugin.calls import StopTurn

REACHED = "cost_reached"
REACHED_BY_TEAM = "cost_reached_team"
# How many of those who spent the most are named.
_NAMED = 3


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
    said = "sub-agents and /btw included"
    if team > 0:
        own, below = dollars(axis.used - team), dollars(team)
        parts |= {"code": REACHED_BY_TEAM, "own": own, "team": below, "who": who}
        said = f"${own} by itself and ${below} by the creatures it spawned ({who})"
    return StopTurn(
        f"the money limit of ${limit} is reached: ${used} used, {said}",
        parts={**parts, "more": more},
    )


def default_uncounted() -> tuple[str, str]:
    """The model of a new creature, and why money for it cannot be counted; empty when
    it can."""
    selector = get_default_model()
    if not selector:
        return "", ""
    try:
        profile = get_profile(selector)
    except ValueError:
        profile = None
    provider = profile.provider if profile else provider_of(selector)
    why = uncounted_by(provider, profile.model if profile else selector)
    return (selector, why) if why else ("", "")


def whole_turns(agent: Any) -> list[str] | None:
    """Whom the limit can stop only between turns: the model of ``agent``, or without one
    the services whose own program works. None when nobody is like that."""
    if agent is None:
        found = package_backends().values()
        return sorted(one.name for one in found if one.is_bound) or None
    if not getattr(type(agent), "is_external_creature", False):
        return None
    return [str(getattr(getattr(agent, "llm", None), "model", "") or "")]


def without_price(cost: dict[str, Any]) -> list[str]:
    """Why some of what ``cost`` holds is not counted in dollars."""
    kinds = (("price", "unpriced"), ("subscription", "covered"))
    return [
        why
        for why, name in kinds
        if cost.get(f"{name}_tokens") or cost.get(f"{name}_media")
    ]


__all__ = [
    "REACHED",
    "REACHED_BY_TEAM",
    "default_uncounted",
    "next_step",
    "reached",
    "whole_turns",
    "who_spent",
    "without_price",
]
