"""Where the tools of an agent work, asked in one way of whatever may have hands."""

from typing import Any


def hands_of(who: Any) -> Any:
    """What works at another place for an agent, a tool context or a registry.

    None for one that works on the computer it lives on, also for None and for a class
    of a package that knows of no places.
    """
    return getattr(who, "hands", None)


__all__ = ["hands_of"]
