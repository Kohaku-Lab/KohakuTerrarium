"""Ends a model's answer together with the block that reads it."""

import inspect
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def closed_after(stream: Any) -> AsyncIterator[Any]:
    """``stream``, closed when the block ends, also one that was not read to its end.

    Takes what the SDKs return (``aclose`` or ``close``) and plain async generators.
    """
    try:
        yield stream
    finally:
        close = getattr(stream, "aclose", None) or getattr(stream, "close", None)
        try:
            ended = close() if close is not None else None
            if inspect.isawaitable(ended):
                await ended
        except Exception as exc:
            logger.warning("A model stream did not close", error=str(exc))
