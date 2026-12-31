"""Ends the managers of sessions with their engine, without loading them for that."""

from typing import Any, Protocol
from weakref import WeakSet


class Ends(Protocol):
    """The managers of one kind, in every engine of this process."""

    async def stop(self, engine: Any) -> None: ...


KINDS: list[Ends] = []
# The engines that end: no manager begins there any more.
ENDING: WeakSet[Any] = WeakSet()


async def stop_all(engine: Any) -> None:
    """Stop the managers of every kind in ``engine``, which ends."""
    ENDING.add(engine)
    for kind in KINDS:
        await kind.stop(engine)


__all__ = ["ENDING", "KINDS", "stop_all"]
