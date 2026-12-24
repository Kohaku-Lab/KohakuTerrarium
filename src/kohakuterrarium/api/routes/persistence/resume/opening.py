"""Wait for a session that this server is still opening."""

from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import HTTPException

from kohakuterrarium.session.errors import SessionNotReadyError
from kohakuterrarium.session.resume.opening import once_open


async def when_open(work: Callable[[], Awaitable[Any]]) -> Any:
    """The result of ``work``, begun again while a file that it reads is being opened."""
    try:
        return await once_open(work)
    except SessionNotReadyError as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "session_opening",
                "message": "This session is still being opened. Try again in a moment.",
            },
        ) from exc


__all__ = ["when_open"]
