"""A clock that only a test moves."""

import asyncio
from typing import Awaitable, Callable


class FakeClock:
    """Stands still until :meth:`advance`; stops at every time somebody waits for."""

    def __init__(self, start: float) -> None:
        self._now = start
        self._waiting: dict[int, tuple[float, asyncio.Event]] = {}
        self._next_key = 0

    def now(self) -> float:
        return self._now

    @property
    def waiters(self) -> int:
        """How many tasks wait for a time now."""
        return len(self._waiting)

    async def wait_until(self, at: float, changed: asyncio.Event) -> None:
        """Return when the clock has reached ``at`` or ``changed`` is set."""
        if at <= self._now or changed.is_set():
            await asyncio.sleep(0)
            return
        reached = asyncio.Event()
        key = self._next_key = self._next_key + 1
        self._waiting[key] = (at, reached)
        waits = [asyncio.ensure_future(e.wait()) for e in (reached, changed)]
        try:
            await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
        finally:
            self._waiting.pop(key, None)
            for wait in waits:
                wait.cancel()

    async def advance(
        self, seconds: float, settled: Callable[[], Awaitable[None]]
    ) -> None:
        """Move on by ``seconds``; ``settled`` waits until everybody waits again."""
        until = self._now + seconds
        await settled()
        while times := [at for at, _ in self._waiting.values() if at <= until]:
            self._now = max(self._now, min(times))
            for at, reached in list(self._waiting.values()):
                if at <= self._now:
                    reached.set()
            await settled()
        self._now = until


__all__ = ["FakeClock"]
