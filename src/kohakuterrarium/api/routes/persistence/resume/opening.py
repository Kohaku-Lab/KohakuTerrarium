"""Wait for a session that this server is still opening."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import HTTPException

from kohakuterrarium.session.errors import SessionNotReadyError

OPENING_SECONDS = 60.0
RETRY_SECONDS = 0.1


async def when_open(work: Callable[[], Awaitable[Any]]) -> Any:
    """The result of ``work``, begun again while a file that it reads is being opened."""
    deadline = time.monotonic() + OPENING_SECONDS
    while True:
        try:
            return await work()
        except SessionNotReadyError as exc:
            if time.monotonic() >= deadline:
                raise HTTPException(
                    status_code=503,
                    detail={
                        "code": "session_opening",
                        "message": "This session is still being opened. "
                        "Try again in a moment.",
                    },
                ) from exc
        await asyncio.sleep(RETRY_SECONDS)


__all__ = ["when_open"]
