"""The nodes and graphs of a session, as a connection to it was opened."""

import asyncio
from typing import Any

from kohakuterrarium.terrarium import TerrariumService
from kohakuterrarium.terrarium.multi_node.channels.reading import cluster_members_for

# How often a connection looks whether its session has the same parts.
_LOOK_SECONDS = 0.5


class TeamChangedError(Exception):
    """A connection has to be opened again: its session has other parts now."""


class SessionParts:
    """What one connection was opened for; empty for a session on a single node."""

    def __init__(self, service: "TerrariumService", session_id: str) -> None:
        self._service = service
        self._session_id = session_id
        self._opened = self._now()

    def _now(self) -> set[tuple[str, str]]:
        return set(cluster_members_for(self._service, self._session_id))

    async def until_changed(self) -> None:
        """Return once the session has other parts than at first and they are settled."""
        before = self._opened
        while True:
            await asyncio.sleep(_LOOK_SECONDS)
            now = self._now()
            if now == before and now != self._opened:
                return
            before = now

    def check(self, frame: dict[str, Any]) -> None:
        """Raise :class:`TeamChangedError` for an input to a session with other parts.

        Only for one with an id: its client sends it again on the next connection.
        """
        if frame.get("type") != "input" or not frame.get("event_id"):
            return
        if self._now() != self._opened:
            raise TeamChangedError(self._session_id)


__all__ = ["SessionParts", "TeamChangedError"]
