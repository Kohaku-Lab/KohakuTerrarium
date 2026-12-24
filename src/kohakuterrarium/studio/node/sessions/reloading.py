"""Which sessions of an engine are being loaded again, for the inputs that arrive then."""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from weakref import WeakKeyDictionary

_loading: WeakKeyDictionary[Any, dict[str, asyncio.Event]] = WeakKeyDictionary()


@contextmanager
def reloading(engine: Any, session_id: str) -> Iterator[None]:
    """While this is open, an input for the session waits in :func:`reloaded`."""
    over = asyncio.Event()
    sessions = _loading.setdefault(engine, {})
    sessions[session_id] = over
    try:
        yield
    finally:
        sessions.pop(session_id, None)
        over.set()


async def reloaded(engine: Any, session_id: str) -> None:
    """Return once the session is not being loaded again."""
    over = _loading.get(engine, {}).get(session_id)
    if over is not None:
        await over.wait()


__all__ = ["reloaded", "reloading"]
