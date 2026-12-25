"""Thinking levels: their order, the option groups that hold them, the nearest one."""

from collections.abc import Iterable, Mapping
from typing import Any

# From least to most, and those that mean no thinking.
REASONING_ORDER = ("none", "off", "minimal", "low", "medium", "high", "xhigh", "max")
NOT_THINKING = ("none", "off")

# Groups whose options are thinking levels.
REASONING_GROUPS = ("reasoning", "thinking")


def level_rank(level: str) -> int:
    """The place of ``level`` from least to most; any other name comes after them."""
    known = level in REASONING_ORDER
    return REASONING_ORDER.index(level) if known else len(REASONING_ORDER)


def in_order(groups: Mapping[str, Any] | None) -> dict[str, dict[str, Any]]:
    """The option groups of a model as they are shown: thinking levels from least to
    most, options of other names after them as they were written."""
    return {
        group: {name: options[name] for name in sorted(options or {}, key=level_rank)}
        for group, options in (groups or {}).items()
    }


def nearest_level(level: str, options: Iterable[str]) -> str:
    """``level`` among ``options``, else the next lower one, else the lowest.

    Empty when ``level`` is no thinking level, or the options hold none.
    """
    if level not in REASONING_ORDER:
        return ""
    offered = [one for one in REASONING_ORDER if one in options]
    if level in offered:
        return level
    still = [one for one in offered if one in NOT_THINKING]
    thinking = [one for one in offered if one not in NOT_THINKING]
    if level in NOT_THINKING:
        return (still or thinking or [""])[0]
    rank = REASONING_ORDER.index(level)
    lower = [one for one in thinking if REASONING_ORDER.index(one) < rank]
    return (lower[-1:] or thinking[:1] or [""])[0]


__all__ = [
    "NOT_THINKING",
    "REASONING_GROUPS",
    "REASONING_ORDER",
    "in_order",
    "level_rank",
    "nearest_level",
]
