"""Names given to sessions and creatures that nobody can write just now.

A session that is being resumed gets a new name once that is over. Who gave it is
answered at once, and the lists show it until then.
"""

import asyncio
from collections.abc import Coroutine, Iterable
from typing import Any, TypeVar

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)
T = TypeVar("T")

# So long whoever gives a name waits to hear that it is written.
GRACE_SECONDS = 1.0

# By saved session or creature: the name, and the task that is to write it.
_given: dict[str, tuple[str, asyncio.Task[Any]]] = {}


async def give_name(
    of: str, name: str, writing: Coroutine[Any, Any, T], answer: T
) -> T:
    """What ``writing`` returns, or ``answer`` when that takes longer; it goes on then."""
    task = asyncio.ensure_future(writing)
    await asyncio.wait({task}, timeout=GRACE_SECONDS)
    if task.done():
        return task.result()
    _given[of] = name, task

    def written(done: asyncio.Task[Any]) -> None:
        if _given.get(of, ("", None))[1] is done:
            del _given[of]
        if not done.cancelled() and (error := done.exception()) is not None:
            logger.warning("A new name was not written", of=of, error=str(error))

    task.add_done_callback(written)
    return answer


def show_given(rows: Iterable[dict[str, Any]], *keys: str) -> None:
    """Call the sessions of ``rows`` by the names given to them; ``keys`` hold their ids."""
    for row in rows if _given else ():
        for key in keys:
            if (given := _given.get(str(row.get(key) or ""))) is not None:
                row["title"] = given[0]


__all__ = ["give_name", "show_given"]
