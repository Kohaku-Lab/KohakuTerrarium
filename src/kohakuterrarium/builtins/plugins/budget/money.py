"""What the budget says of money, and what it cannot count."""

from typing import Any

from kohakuterrarium.llm.cost import provider_of, uncounted_by
from kohakuterrarium.llm.profiles.resolve import get_default_model, get_profile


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


def without_price(cost: dict[str, Any]) -> list[str]:
    """Why some of what ``cost`` holds is not counted in dollars."""
    kinds = (("price", "unpriced"), ("subscription", "covered"))
    return [
        why
        for why, name in kinds
        if cost.get(f"{name}_tokens") or cost.get(f"{name}_media")
    ]


__all__ = [
    "default_uncounted",
    "without_price",
]
