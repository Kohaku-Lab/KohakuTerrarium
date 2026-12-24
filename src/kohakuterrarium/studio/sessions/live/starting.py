"""The starts of sessions that are under way in this process.

Each runs in a task of its own, so that a deletion of its session can end it. A
session is on the live list from the moment its file is made. Until its start is
over, its row has ``starting`` = {boot, comes_back}, by which ``live.unfinished``
clears up a file in which the start did not even get to the creatures.
"""

import asyncio
from collections.abc import Awaitable, Callable, Collection, Coroutine, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.errors import ConflictError
from kohakuterrarium.session.files import session_key
from kohakuterrarium.session.store.lifecycle.open import finish_owned
from kohakuterrarium.studio.sessions.live.registry import live_sessions, path_key
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)
T = TypeVar("T")

# So long a deletion waits for a start that clears up after itself.
CLEAR_UP_SECONDS = 60.0


@dataclass(eq=False)
class _Start:
    """One start, and the files it made: whether each of them was opened."""

    comes_back: bool
    made: dict[str, bool] = field(default_factory=dict)
    over: bool = False
    task: asyncio.Task[Any] | None = None
    # Whether somebody deletes its session.
    unwanted: bool = False


_under_way: set[_Start] = set()
_start: ContextVar[_Start | None] = ContextVar("session_start", default=None)


def _current() -> _Start | None:
    # Tasks of a creature keep the context they were made in.
    start = _start.get()
    return None if start is None or start.over else start


async def as_start(
    work: Coroutine[Any, Any, T],
    undo: Callable[[T], Awaitable[None]],
    *,
    comes_back: bool = True,
) -> T:
    """Do ``work``, the start of a session, which clears up when it is cancelled.

    Without ``comes_back`` whoever starts it does so again by itself, and what is left
    of a cut one is not opened. ``undo`` takes back a session that nobody waits for any
    more. Raises :class:`ConflictError` when the session is deleted meanwhile.
    """
    start = _Start(comes_back)
    with _files_of(start):
        task = start.task = asyncio.ensure_future(work)
        try:
            return await task
        except asyncio.CancelledError:
            if task.done() and not task.cancelled() and task.exception() is None:
                await finish_owned(undo(task.result()))
            if start.unwanted and task.cancelled():
                raise ConflictError(
                    "The session was deleted while it started"
                ) from None
            raise


async def end_starts(paths: Collection[str | Path]) -> None:
    """End the starts that made one of these session files; they clear up first."""
    keys = {session_key(path) for path in paths}
    found = [
        one for one in _under_way if not keys.isdisjoint(map(session_key, one.made))
    ]
    for one in found:
        if not one.unwanted:
            one.unwanted = True
            one.task.cancel()
    if not found:
        return
    tasks = {one.task for one in found}
    _done, left = await asyncio.wait(tasks, timeout=CLEAR_UP_SECONDS)
    if left:
        logger.warning("a start does not end for a deletion", files=sorted(keys))


@contextmanager
def _files_of(start: _Start) -> Iterator[None]:
    """The files made in here belong to ``start``, which is over when this ends."""
    token = _start.set(start)
    _under_way.add(start)
    try:
        yield
    finally:
        start.over = True
        _under_way.discard(start)
        _start.reset(token)
        for path, opened in start.made.items():
            if opened and Path(path).exists():
                live_sessions().update(path, starting=None)
            else:
                live_sessions().remove(path)


def file_made(session_id: str, path: str | Path, session_dir: str | Path) -> None:
    """A start is about to make the session file ``path`` (requires blocking)."""
    start = _current()
    if start is None:
        return
    start.made[str(path)] = False
    live_sessions().add(
        path,
        session_id=session_id,
        session_dir=str(session_dir),
        boot_id=run_state.BOOT_ID,
        server=run_state.SERVER_KEY,
        starting={"boot": run_state.BOOT_ID, "comes_back": start.comes_back},
    )


def store_opened(path: str | Path) -> None:
    """The session file ``path`` is open; a start that made it has something to keep."""
    start = _current()
    for made in start.made if start is not None else ():
        if path_key(made) == path_key(path):
            start.made[made] = True


__all__ = ["as_start", "end_starts", "file_made", "store_opened"]
