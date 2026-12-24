"""Waiting for a change on a screen that does not tell of one."""

import asyncio
import time
from collections.abc import Awaitable, Callable

LOOK_EVERY_S = 0.1


async def changed(
    look: Callable[[], Awaitable[bytes | None]], wait: float
) -> bytes | None:
    """The first picture ``look`` gives within ``wait`` seconds; it is asked at least once."""
    until = time.monotonic() + wait
    while (picture := await look()) is None:
        left = until - time.monotonic()
        if left <= 0:
            return None
        await asyncio.sleep(min(left, LOOK_EVERY_S))
    return picture
