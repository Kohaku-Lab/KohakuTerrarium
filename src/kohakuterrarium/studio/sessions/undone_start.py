"""Take back what a start on a worker added when a later step of it fails."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from kohakuterrarium.session.store.lifecycle.open import finish_owned
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def undone_on_failure(undo: Callable[[], Awaitable[None]]) -> AsyncIterator[None]:
    """Run ``undo`` to its end when the block fails or is cancelled.

    The caller always gets the failure of the block, not one of ``undo``.
    """

    async def take_back() -> None:
        try:
            await undo()
        except Exception:
            logger.warning("A failed start was not taken back", exc_info=True)

    try:
        yield
    except BaseException:
        await finish_owned(take_back())
        raise


__all__ = ["undone_on_failure"]
