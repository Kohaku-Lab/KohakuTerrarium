"""The lock that calls changing shared files take in turn, and who holds it."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass

from kohakuterrarium.utils.work_clock import WaitGroup, WorkClock, within

# Seconds of waiting after which a call says that it waits, and for what.
SHOW_AFTER_SECONDS = 1.0


@dataclass(eq=False)
class LockedCall:
    """A call that holds the lock or waits for it; ``about`` is its command or file."""

    job_id: str
    tool_name: str
    about: str = ""
    since: float = 0.0

    def __str__(self) -> str:
        about = f": {self.about}" if self.about else ""
        return f"{self.job_id} ({self.tool_name}{about})"


class SerialLock:
    """One call at a time; the others wait and tell ``on_wait`` whom they wait for.

    ``on_wait(call, holder)`` is called once a wait is worth showing, again when
    another call takes the lock first, and with ``None`` when the wait is over.
    """

    def __init__(
        self, on_wait: Callable[[LockedCall, LockedCall | None], None]
    ) -> None:
        self._lock = asyncio.Lock()
        self._on_wait = on_wait
        self._shown: list[LockedCall] = []
        self.holder: LockedCall | None = None
        # Paused while the holder waits for a person.
        self.waits = WaitGroup()

    def locked(self) -> bool:
        """Whether a call holds the lock."""
        return self._lock.locked()

    async def acquire(
        self, call: LockedCall, seconds: float, clock: WorkClock | None = None
    ) -> bool:
        """Take the lock for ``call``; False when ``seconds`` passed without it.

        ``clock`` counts only the time nobody waits for a person; without it every
        second counts. ``seconds`` 0 waits as long as it takes.
        """

        async def take() -> None:
            await self._lock.acquire()
            self._now_held_by(call)

        showing = asyncio.create_task(self._show(call))
        try:
            with self.waits.followed(*([clock] if clock else [])):
                if seconds > 0:
                    await within(take(), seconds, clock=clock)
                else:
                    await take()
            return True
        except asyncio.TimeoutError:
            return False
        except BaseException:
            self.release(call)
            raise
        finally:
            showing.cancel()
            if call in self._shown:
                self._shown.remove(call)
                self._on_wait(call, None)

    def release(self, call: LockedCall) -> None:
        """Let the next call have the lock, if ``call`` holds it."""
        if self.holder is call:
            self.holder = None
            self._lock.release()

    def _now_held_by(self, call: LockedCall) -> None:
        call.since = time.monotonic()
        self.holder = call
        for waiting in self._shown:
            if waiting is not call:
                self._on_wait(waiting, call)

    async def _show(self, call: LockedCall) -> None:
        await asyncio.sleep(SHOW_AFTER_SECONDS)
        self._shown.append(call)
        if self.holder is not None:
            self._on_wait(call, self.holder)


__all__ = ["LockedCall", "SerialLock"]
