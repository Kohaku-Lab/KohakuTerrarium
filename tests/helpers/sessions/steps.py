"""Hold work of KT at one of the steps it does on another thread."""

import asyncio
from collections.abc import Callable
from typing import Any


class Steps:
    """Counts the calls of ``asyncio.to_thread``; the one numbered ``hold`` stands still
    once it is done, until :meth:`let_go`.

    ``reached`` is set then. A work with fewer steps never gets there.
    """

    def __init__(self, monkeypatch: Any) -> None:
        self.count = 0
        self.hold = -1
        self.reached = asyncio.Event()
        self._goes_on = asyncio.Event()
        to_thread = asyncio.to_thread

        async def step(work: Callable[..., Any], /, *args: Any, **kwargs: Any) -> Any:
            number, self.count = self.count, self.count + 1
            done = await to_thread(work, *args, **kwargs)
            if number == self.hold:
                self.reached.set()
                await self._goes_on.wait()
            return done

        monkeypatch.setattr(asyncio, "to_thread", step)

    def begin(self, hold: int) -> None:
        """Count from 0 again and hold the step ``hold``."""
        self.count, self.hold = 0, hold
        self.reached, self._goes_on = asyncio.Event(), asyncio.Event()

    def let_go(self) -> None:
        self.hold = -1
        self._goes_on.set()

    async def is_held(self, work: asyncio.Task) -> bool:
        """Wait until ``work`` stands still; False when it ended before."""
        held = asyncio.create_task(self.reached.wait())
        await asyncio.wait({work, held}, return_when=asyncio.FIRST_COMPLETED)
        held.cancel()
        if not self.reached.is_set():
            self.let_go()
        return self.reached.is_set()
