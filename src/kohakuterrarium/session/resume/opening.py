"""Wait for a session file that this process is just opening."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import TypeVar

from kohakuterrarium.session.errors import SessionNotReadyError

T = TypeVar("T")

OPENING_SECONDS = 60.0
RETRY_SECONDS = 0.1


async def once_open(work: Callable[[], Awaitable[T]]) -> T:
    """The result of ``work``, begun again while a file that it reads is being opened.

    Raises :class:`SessionNotReadyError` when that takes longer than a minute.
    """
    deadline = time.monotonic() + OPENING_SECONDS
    while True:
        try:
            return await work()
        except SessionNotReadyError:
            if time.monotonic() >= deadline:
                raise
        await asyncio.sleep(RETRY_SECONDS)


__all__ = ["once_open"]
