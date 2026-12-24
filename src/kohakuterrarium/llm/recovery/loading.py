"""Wait for a server that is there while it still reads its model from the disk."""

import asyncio
import time

from kohakuterrarium.llm.recovery.errors import is_loading, retry_after
from kohakuterrarium.llm.recovery.status import RecoveryPhase

LONGEST_S = 15 * 60.0
_AGAIN_S = 2.0


class Loading:
    """The wait of one request for the model that shall answer it."""

    def __init__(self) -> None:
        self._began = time.monotonic()
        self._shown: RecoveryPhase | None = None

    async def wait(self, exc: BaseException) -> bool:
        """Wait a little when ``exc`` says that the model loads; whether to ask again."""
        if not is_loading(exc) or time.monotonic() - self._began > LONGEST_S:
            return False
        if self._shown is None:
            self._shown = RecoveryPhase()
        await self._shown.show("loading")
        told = retry_after(exc)
        await asyncio.sleep(_AGAIN_S if told is None else min(max(told, 0.0), 30.0))
        return True

    async def over(self) -> None:
        """Say that nothing is waited for any more."""
        if self._shown is not None:
            await self._shown.show(None)


__all__ = ["LONGEST_S", "Loading"]
