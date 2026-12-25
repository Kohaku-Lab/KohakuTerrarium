"""Closes what is kept open by name once nobody has used it for a while."""

import asyncio
from collections.abc import Callable

from kohakuterrarium.utils.timing.clock import awake

UNUSED_SECONDS = 60.0
# Between two that are closed, for what else the loop has to do.
_PAUSE = 0.05


class Unused:
    """Calls ``close`` with each name that was not ``used`` for ``UNUSED_SECONDS``.

    A time in which the computer slept does not count. Outside of a running loop
    nothing is closed.
    """

    def __init__(self, close: Callable[[str], None]) -> None:
        self._close = close
        # Since when each name is unused, the longest first.
        self._since: dict[str, float] = {}
        self._timer: asyncio.TimerHandle | None = None

    def used(self, name: str) -> None:
        self._since.pop(name, None)
        self._since[name] = awake()
        if self._timer is None:
            self._plan()

    def gone(self, name: str) -> None:
        """Somebody else closed it."""
        self._since.pop(name, None)

    def stop(self) -> None:
        self._since.clear()
        self._plan()

    def _left(self) -> float:
        """Seconds until the longest unused one is to be closed."""
        return next(iter(self._since.values())) + UNUSED_SECONDS - awake()

    def _plan(self) -> None:
        """Look again when the next one is due."""
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        if not self._since:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._timer = loop.call_later(max(self._left(), _PAUSE), self._look)

    def _look(self) -> None:
        self._timer = None
        if self._since and self._left() <= 0:
            name = next(iter(self._since))
            del self._since[name]
            self._close(name)
        self._plan()


__all__ = ["UNUSED_SECONDS", "Unused"]
