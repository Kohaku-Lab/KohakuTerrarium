"""What is just coming into an engine, so that a stop or a deletion can end it.

A start of a session, a resume, a recipe or a creature that joins a graph runs in a task
of its own here. Who ends it waits until it has cleared up after itself; who asked for it
gets :class:`EndedMeanwhileError`.
"""

import asyncio
from collections.abc import Awaitable, Callable, Coroutine
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, TypeVar

from kohakuterrarium.errors import EndedMeanwhileError
from kohakuterrarium.session.store.lifecycle.open import finish_owned
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)
T = TypeVar("T")

# So long a stop waits for something that clears up after itself.
CLEAR_UP_SECONDS = 60.0


@dataclass(eq=False)
class Arrival:
    """One thing that comes, with the graphs it has reached."""

    graphs: set[str] = field(default_factory=set)
    task: asyncio.Task[Any] | None = None
    over: bool = False
    # What became of its session: "stopped", "deleted"; empty while it is wanted.
    ended: str = ""


# What the running code is a part of, the outermost first.
_part_of: ContextVar[tuple[Arrival, ...]] = ContextVar("arrivals", default=())


def part_of() -> tuple[Arrival, ...]:
    """What the running code brings in now, the outermost first."""
    # Tasks of a creature keep the context they were made in.
    return tuple(one for one in _part_of.get() if not one.over)


class Arrivals:
    """Everything that is coming into one engine."""

    def __init__(self) -> None:
        self._under_way: set[Arrival] = set()

    async def run(
        self,
        work: Coroutine[Any, Any, T],
        undo: Callable[[T], Awaitable[None]] | None = None,
        *,
        arrival: Arrival | None = None,
    ) -> T:
        """Do ``work``, which clears up when it is cancelled, so that it can be ended.

        ``undo`` takes back what has just come when nobody waits for it any more.
        """
        one = arrival or Arrival()
        token = _part_of.set((*part_of(), one))
        self._under_way.add(one)
        try:
            task = one.task = asyncio.ensure_future(work)
            try:
                return await task
            except asyncio.CancelledError:
                came = task.done() and not task.cancelled()
                if undo is not None and came and task.exception() is None:
                    await finish_owned(undo(task.result()))
                if one.ended and task.cancelled():
                    raise EndedMeanwhileError(one.ended) from None
                raise
        finally:
            one.over = True
            self._under_way.discard(one)
            _part_of.reset(token)

    def reached(self, graph_id: str) -> None:
        """What the running code brings in is in ``graph_id`` now."""
        for one in part_of():
            one.graphs.add(graph_id)

    def is_coming(self, graph_id: str) -> bool:
        """Whether something still comes into ``graph_id``, so that not all of it is here."""
        return any(graph_id in one.graphs for one in self._under_way)

    def brings(self, graph_id: str) -> bool:
        """Whether the running code is a part of what brings ``graph_id`` in."""
        return any(graph_id in one.graphs for one in part_of())

    async def end(self, wanted: Callable[[Arrival], bool], how: str) -> bool:
        """End all that ``wanted`` picks; whether there was any. ``how`` is for
        :class:`EndedMeanwhileError`. What the caller itself is a part of goes on."""
        own = part_of()
        found = [one for one in self._under_way if one not in own and wanted(one)]
        for one in found:
            if not one.ended:
                one.ended = how
                one.task.cancel()
        if found:
            tasks = {one.task for one in found}
            _done, left = await asyncio.wait(tasks, timeout=CLEAR_UP_SECONDS)
            if left:
                logger.warning("a start does not end", ended=how, left=len(left))
        return bool(found)

    async def end_in(self, graph_id: str, how: str = "stopped") -> bool:
        """End all that comes into ``graph_id``; whether there was any."""
        return await self.end(lambda one: graph_id in one.graphs, how)


__all__ = ["Arrival", "Arrivals", "part_of"]
