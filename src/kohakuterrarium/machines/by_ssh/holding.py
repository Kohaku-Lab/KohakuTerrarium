"""Which KT keeps the servers, of several with one config folder, also on several computers."""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path

from kohakuterrarium.utils.process.claim import (
    COUNT_SECONDS,
    Claim,
    Held,
    Watch,
    held,
    read_claim,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How often the others look whether the one has ended.
_LOOK_S = 10.0
# Two that take it in the same moment see here which of them has it.
_SETTLE_S = 1.0


class Holding:
    """``gained`` is awaited once this KT keeps them, ``lost`` once another one does."""

    def __init__(
        self,
        path: Path,
        gained: Callable[[], Awaitable[None]],
        lost: Callable[[], Awaitable[None]],
    ) -> None:
        self._path, self._claim = path, Claim(path)
        self._gained, self._lost = gained, lost
        self._task: asyncio.Task[None] | None = None
        self._decided = asyncio.Event()
        self.holds = False

    def begin(self) -> None:
        """Keep them as soon as nobody else does."""
        if self._task is None:
            self._decided.clear()
            self._task = asyncio.create_task(self._run())

    async def asked(self) -> bool:
        """Whether this KT keeps them, which begins with this if nobody else does."""
        self.begin()
        await self._decided.wait()
        return self.holds

    async def end(self) -> None:
        """Leave them to others."""
        task, self._task, self.holds = self._task, None, False
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await asyncio.to_thread(self._claim.release)

    async def _run(self) -> None:
        while True:
            await self._until_free()
            if not await self._takes():
                continue
            self.holds = True
            await self._gained()
            self._decided.set()
            while await self._counts():
                await asyncio.sleep(COUNT_SECONDS)
            logger.warning("another KT keeps the servers now")
            self.holds = False
            await self._lost()

    async def _until_free(self) -> None:
        watch = Watch()
        while True:
            claim = await asyncio.to_thread(read_claim, self._path)
            where = await asyncio.to_thread(held, claim)
            if where is Held.NOBODY:
                return
            if where is Held.ELSEWHERE and watch.is_gone(claim):
                return
            self._decided.set()
            await asyncio.sleep(_LOOK_S)

    async def _takes(self) -> bool:
        try:
            await asyncio.to_thread(self._claim.take)
        except OSError as error:
            # Nothing can be kept there, and so nobody else has it either.
            logger.warning("no claim on the servers", error=str(error))
            return True
        await asyncio.sleep(_SETTLE_S)
        return await self._counts()

    async def _counts(self) -> bool:
        try:
            return await asyncio.to_thread(self._claim.renew)
        except FileNotFoundError:
            return await self._takes()
        except (OSError, ValueError, KeyError) as error:
            logger.warning("the claim on the servers is not renewed", error=str(error))
            return True


__all__ = ["Holding"]
