"""Programs that ended commands of creatures left running, until they end or are ended."""

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.process.left import LeftBehind

logger = get_logger(__name__)

# Of a longer command its beginning is kept.
MAX_COMMAND = 2000
# The console of a command goes a moment after it on Windows.
_TELL_AFTER_SECONDS = 1.0


@dataclass
class Left:
    """What one command left running, and whose it is.

    ``graph_id`` is where its creature was seen last.
    """

    programs: LeftBehind
    tool: str
    command: str
    creature: str
    creature_id: str
    graph_id: str = ""
    since: float = field(default_factory=time.time)
    id: str = field(default_factory=lambda: f"left_{uuid4().hex[:8]}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "tool": self.tool,
            "command": self.command,
            "creature": self.creature,
            "creature_id": self.creature_id,
            "graph_id": self.graph_id,
            "since": self.since,
        }


class LeftRunning:
    """All of it on one engine, or of one agent alone; it outlives the creatures.

    It is known as long as KT runs. The programs themselves go on after that.
    """

    def __init__(self) -> None:
        self._all: dict[str, Left] = {}

    def note(self, programs: LeftBehind, **about: str) -> None:
        """Keep what a command left; ``about`` are the other fields of :class:`Left`."""
        about["command"] = about["command"][:MAX_COMMAND]
        left = Left(programs, **about)
        self._all[left.id] = left
        asyncio.get_running_loop().call_later(_TELL_AFTER_SECONDS, self._tell, left)

    def _tell(self, left: Left) -> None:
        if left.programs.runs():
            logger.info(
                "A command left something running", tool=left.tool, left=left.id
            )

    def running(self) -> list[Left]:
        """What still runs, the oldest first."""
        self._all = {id: one for id, one in self._all.items() if one.programs.runs()}
        return list(self._all.values())

    def moved(self, creature_id: str, graph_id: str) -> None:
        """Note where the creature is, or was when it left."""
        for one in self._all.values():
            if one.creature_id == creature_id:
                one.graph_id = graph_id

    async def end(self, left_id: str) -> bool | None:
        """End one; None when it is not there any more, False when it does not end."""
        left = self._all.get(left_id)
        if left is None or not left.programs.runs():
            return None
        return await left.programs.end()


__all__ = ["Left", "LeftRunning"]
