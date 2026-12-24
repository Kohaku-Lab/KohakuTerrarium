"""Which session stands for one that was merged into another."""

from collections.abc import Callable, Hashable
from typing import TypeVar

Name = TypeVar("Name", bound=Hashable)


def home_of(name: Name, following: Callable[[Name], Name | None]) -> Name:
    """The session at the end of the merges of ``name``; itself when they form a loop.

    ``following`` gives the one a session went into, or None when that is not there.
    """
    seen = [name]
    while (after := following(seen[-1])) is not None:
        if after in seen:
            return name
        seen.append(after)
    return seen[-1]


__all__ = ["home_of"]
