"""What the budget says of money, and what it cannot count."""

import math
from typing import Any

from kohakuterrarium.core.budget import BudgetAxis
from kohakuterrarium.llm.cost import provider_of, uncounted_by
from kohakuterrarium.llm.profiles.backend_registry import package_backends
from kohakuterrarium.llm.profiles.resolve import get_default_model, get_profile
from kohakuterrarium.modules.plugin.calls import StopTurn

REACHED = "cost_reached"


def dollars(amount: float) -> str:
    """``5.00``, and ``0.0042`` for what is less than ten cents."""
    whole = amount == 0 or amount >= 0.1
    return f"{amount:.2f}" if whole else f"{amount:.4f}"


def next_step(used: float, reached: float, step: float) -> float:
    """What is added to a limit that is ``reached``: as often ``step`` as it takes."""
    return step * (math.floor(max(0.0, used - reached) / step) + 1)


def reached(axis: BudgetAxis, step: float) -> StopTurn:
    """The end of a turn whose money is used up; ``step`` is the limit as it was set."""
    limit, used = dollars(axis.hard), dollars(axis.used)
    more = dollars(next_step(axis.used, axis.hard, step))
    return StopTurn(
        f"the money limit of ${limit} is reached: ${used} used, sub-agents included",
        parts={"code": REACHED, "limit": limit, "used": used, "more": more},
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
    "default_uncounted",
    "dollars",
    "next_step",
    "reached",
    "whole_turns",
    "without_price",
]
