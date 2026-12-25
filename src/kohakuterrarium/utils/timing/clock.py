"""The clocks of this computer: the one on the wall, and what stands still in a sleep."""

import asyncio
import ctypes
import os
import sys
import threading
import time
from collections.abc import Callable

from kohakuterrarium.utils.timing.together import until_next

# A sleeping machine and a changed clock are noticed after this long at the latest.
LOOK_AGAIN_S = 60.0
# Less than this is a correction that every computer makes now and then.
SET_BACK_S = 60.0
# How often a process looks whether it stood still, and how late a look proves it.
_LOOK_S = 2.0
_LATE_S = 5.0


# On a Mac this one goes on while the computer sleeps, unlike ``time.monotonic``.
_ELAPSED = {"linux": "CLOCK_BOOTTIME", "darwin": "CLOCK_MONOTONIC"}.get(sys.platform)


def elapsed() -> float:
    """Seconds since some moment; a sleep counts, a changed clock does not."""
    if _ELAPSED is None:
        return time.monotonic()
    return time.clock_gettime(getattr(time, _ELAPSED))


class AwakeTime:
    """The seconds in which this process could work.

    A time in which the computer slept, or the process was held, is left out. The
    first use starts a thread that looks every ``_LOOK_S`` seconds.
    """

    def __init__(self, total: Callable[[], float] = elapsed) -> None:
        self._total = total
        self._lock = threading.Lock()
        self._seen: float | None = None
        self._stood = 0.0
        # Never set: the thread waits for it between two looks.
        self._over = threading.Event()

    def __call__(self) -> float:
        """Now, on a clock that stands still with this process."""
        with self._lock:
            now = self._total()
            if self._seen is None:
                threading.Thread(
                    target=self._look_on, name="kt-awake", daemon=True
                ).start()
            elif (late := now - self._seen - _LOOK_S) > _LATE_S:
                self._stood += late
            self._seen = now
            return now - self._stood

    def stood_still(self) -> float:
        """Seconds that were left out so far."""
        self()
        return self._stood

    def _look_on(self) -> None:
        while not self._over.wait(until_next(_LOOK_S)):
            self()


awake = AwakeTime()


def follow_time_zone() -> None:
    """Have local times follow a time zone that was changed while this process runs."""
    if hasattr(time, "tzset"):
        time.tzset()
    elif os.name == "nt":
        ctypes.CDLL("ucrtbase")._tzset()


class Clock:
    """The time of this computer."""

    def now(self) -> float:
        return time.time()

    def elapsed(self) -> float:
        """Seconds since some moment, whatever the clock on the wall is set to."""
        return elapsed()

    def stood_still(self) -> float:
        """Seconds so far in which the computer slept or this process was held."""
        return awake.stood_still()

    async def wait(self, seconds: float, changed: asyncio.Event) -> None:
        """Return after ``seconds``, those of a sleep included, or when ``changed`` is set."""
        end = elapsed() + seconds
        while (left := end - elapsed()) > 0 and not changed.is_set():
            try:
                await asyncio.wait_for(changed.wait(), min(left, LOOK_AGAIN_S))
            except asyncio.TimeoutError:
                continue

    async def wait_until(self, at: float, changed: asyncio.Event) -> None:
        """Return when it is ``at`` or ``changed`` is set.

        Also when the clock was set back: ``at`` was counted from a wrong time then.
        """
        began = self.now() - elapsed()
        while (left := at - self.now()) > 0 and not changed.is_set():
            if self.now() - elapsed() < began - SET_BACK_S:
                return
            try:
                await asyncio.wait_for(changed.wait(), min(left, LOOK_AGAIN_S))
            except asyncio.TimeoutError:
                follow_time_zone()


__all__ = ["AwakeTime", "Clock", "LOOK_AGAIN_S", "awake", "elapsed", "follow_time_zone"]
