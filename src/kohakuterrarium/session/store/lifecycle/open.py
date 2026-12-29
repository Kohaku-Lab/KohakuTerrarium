"""Stores opened off the event loop for one owner, closed also when it is cancelled."""

import asyncio
import os
import time
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, TypeVar

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.building import building_name, discard
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.vault.apart.process import database_copy
from kohakuterrarium.session.vault.read import has_wal
from kohakuterrarium.utils.file.computer import disk_full
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)
_T = TypeVar("_T")

# How long a session that stops may take to close its file, and how often that is looked at.
_CLOSING_SECONDS, _LOOK_SECONDS = 10.0, 0.05


async def once_closed(work: Callable[..., _T], /, *args: Any, **kwargs: Any) -> _T:
    """Do ``work`` off-loop in the file of a session that has stopped.

    A session is off the engine a moment before its file is closed; ``work`` that finds
    it open in this process is done again until then.
    """
    end = time.monotonic() + _CLOSING_SECONDS
    while True:
        try:
            return await asyncio.to_thread(work, *args, **kwargs)
        except SessionLockedError as exc:
            if exc.holder_pid != os.getpid() or time.monotonic() > end:
                raise
        await asyncio.sleep(_LOOK_SECONDS)


async def _finish_cleanup(task: asyncio.Task[_T]) -> _T:
    """Finish an owned operation even when its waiter is cancelled again."""
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            continue
    return task.result()


async def finish_owned(work: Coroutine[Any, Any, _T]) -> _T:
    """Run ``work`` to its end; a cancelled caller is cancelled only after it."""
    task = asyncio.create_task(work)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await _finish_cleanup(task)
        raise


async def close_owned(store: SessionStore) -> None:
    """Close a store off-loop, also for a caller that is cancelled meanwhile.

    A thread that was not free yet would else never do it, and the file stay open.
    """
    await finish_owned(asyncio.to_thread(store.close, update_status=False))


async def open_owned_store(
    opener: Callable[..., SessionStore], /, *args: Any, **kwargs: Any
) -> SessionStore:
    """Open off-loop; a cancelled handoff closes the unclaimed store off-loop."""
    opening = asyncio.create_task(asyncio.to_thread(opener, *args, **kwargs))
    try:
        return await asyncio.shield(opening)
    except asyncio.CancelledError:
        try:
            store = await _finish_cleanup(opening)
        except Exception:
            logger.warning("Session open failed after cancellation", exc_info=True)
        else:
            closing = asyncio.create_task(
                asyncio.to_thread(store.close, update_status=False)
            )
            try:
                await _finish_cleanup(closing)
            except Exception:
                logger.warning("Cancelled session open cleanup failed", exc_info=True)
        raise


def _copied(file: Path, copy: Path) -> bool:
    """Whether ``copy`` is now what ``file`` was at one moment.

    Without a write-ahead log a reader would stop the writer, so nothing is copied.
    """
    if not has_wal(file):
        return False
    try:
        database_copy(file, copy)
    except Exception as exc:
        if disk_full(exc) is None:
            raise
        return False
    return True


@asynccontextmanager
async def copied_beside(store: SessionStore) -> AsyncIterator[SessionStore]:
    """An open store as it is at this moment, for work that reads much of it.

    It is read from a copy of the file, whose ``original`` is ``store``: that one goes
    on taking rows meanwhile. Where no copy can be made it is ``store`` itself.
    """
    await store.run(store.flush)
    file = Path(store.path)
    copy = building_name(file.with_name(f"{file.name}.copy"))
    try:
        if not await finish_owned(asyncio.to_thread(_copied, file, copy)):
            yield store
            return
        beside = await open_owned_store(SessionStore.open_readonly, copy, snapshot=True)
        beside.original = store
        try:
            yield beside
        finally:
            await close_owned(beside)
    finally:
        await finish_owned(asyncio.to_thread(discard, copy))
