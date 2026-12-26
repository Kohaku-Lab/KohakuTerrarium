"""What was found out about a config that may come many times and stays the same."""

import hashlib
import marshal
from collections.abc import Callable
from typing import Any, Generic, TypeVar

Found = TypeVar("Found")

# Answers that one question keeps; a team saves the configs of all its creatures at once.
_KEPT = 4096


def _digest(value: Any) -> bytes | None:
    """What only equal values share; None for one that is not made of plain ones."""
    try:
        # The first form of it depends on nothing but the content.
        said = marshal.dumps(value, 0)
    except ValueError:
        return None
    return hashlib.blake2b(said, digest_size=16).digest()


class Judged(Generic[Found]):
    """``find``, asked once for each content of its first argument.

    ``find`` depends on its arguments alone, and what it gives is not changed by
    anybody. The other arguments can be keys of a dict.
    """

    def __init__(self, find: Callable[..., Found]) -> None:
        self._find = find
        self._known: dict[tuple[Any, ...], Found] = {}

    def __call__(self, value: Any, *more: Any) -> Found:
        if (digest := _digest(value)) is None:
            return self._find(value, *more)
        key = (digest, *more)
        try:
            return self._known[key]
        except KeyError:
            found = self._find(value, *more)
        if len(self._known) >= _KEPT:
            self._known.clear()
        self._known[key] = found
        return found


__all__ = ["Judged"]
