"""Messages for session files that cannot be written now: on a full disk, or while somebody
else has them open."""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

AGAIN_SECONDS = 1.0
# How many messages wait at most, those of all sessions together.
_MOST = 100_000


class LateMessages:
    """Keeps them in their order until ``write`` writes those of a session.

    It is tried every ``AGAIN_SECONDS``, raises while that fails, and calls ``take``.
    """

    def __init__(self, write: Callable[[str], Any]) -> None:
        self._write = write
        self._of: dict[str, list[tuple[str, Any]]] = {}
        self._timer: asyncio.TimerHandle | None = None

    def __contains__(self, session_id: str) -> bool:
        return session_id in self._of

    def keep(self, session_id: str, kind: str, message: Any) -> None:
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
        """Try a last time."""
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
            self._try()

    def _plan(self) -> None:
        if self._of and self._timer is None:
            loop = asyncio.get_running_loop()
            self._timer = loop.call_later(AGAIN_SECONDS, self._look)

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
