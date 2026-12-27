"""Messages for session files that cannot be written now: on a full disk, or while somebody
else has them open."""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# The first pause and the longest: most files are free again within a moment, and until
# then the messages are in memory alone.
_SOON_SECONDS = 0.05
AGAIN_SECONDS = 1.0
# How many messages wait at most, those of all sessions together.
_MOST = 100_000


class LateMessages:
    """Keeps them in their order until ``write`` writes those of a session.

    It is tried after a moment and then up to ``AGAIN_SECONDS`` apart, raises while that
    fails, and calls ``take``.
    """

    def __init__(self, write: Callable[[str], Any]) -> None:
        self._write = write
        self._of: dict[str, list[tuple[str, Any]]] = {}
        self._timer: asyncio.TimerHandle | None = None
        self._pause = _SOON_SECONDS
        self._stopped = False

    def __contains__(self, session_id: str) -> bool:
        return session_id in self._of

    def keep(self, session_id: str, kind: str, message: Any) -> None:
        if self._stopped:
            return
        late = self._of.setdefault(session_id, [])
        room = _MOST - sum(map(len, self._of.values()))
        if room > 0:
            late.append((kind, message))
        if room == 1:
            logger.error("too much waits for session files, they miss what follows")
        self._plan()

    def take(self, session_id: str) -> list[tuple[str, Any]]:
        """What waits for a session, which does not wait any more."""
        return self._of.pop(session_id, [])

    def give_back(self, session_id: str, messages: list[tuple[str, Any]]) -> None:
        """Have ``messages``, which were taken, wait on before those that came since."""
        if messages:
            self._of[session_id] = messages + self._of.get(session_id, [])
            self._plan()

    def stop(self) -> None:
        """Try a last time, and keep nothing from now on: the machines send it again."""
        if self._of:
            self._try()
        self._stopped = True
        self._of.clear()
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _plan(self) -> None:
        if self._timer is not None:
            return
        if not self._of:
            self._pause = _SOON_SECONDS
            return
        self._timer = asyncio.get_running_loop().call_later(self._pause, self._look)
        self._pause = min(2 * self._pause, AGAIN_SECONDS)

    def _look(self) -> None:
        self._timer = None
        self._try()
        self._plan()

    def _try(self) -> None:
        """Write the files that something waits for, until one cannot be written."""
        for session_id in list(self._of):
            try:
                self._write(session_id)
            except Exception:
                # Another one is tried first the next time.
                self._of[session_id] = self._of.pop(session_id)
                return


__all__ = ["AGAIN_SECONDS", "LateMessages"]
