"""Cancellation-safe ownership transfer for stores opened off the event loop."""

import asyncio
import os
import time
from collections.abc import Callable, Coroutine
from typing import Any, TypeVar

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.store import SessionStore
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
