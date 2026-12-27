"""Programs that ended commands of creatures left running, until they end or are ended."""

import asyncio
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

from kohakuterrarium.core.jobs.left_kept import Kept, LeftOnDisk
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

    With ``sessions``, the folder of the saved sessions, it also knows what a KT that
    has ended left there: the programs themselves go on after KT.
    """

    def __init__(self, sessions: str | Path | None = None) -> None:
        self._all: dict[str, Left] = {}
        self._disk = LeftOnDisk(sessions) if sessions else None
        self._earlier: asyncio.Future[list[Kept]] | None = None
        self._writing: set[asyncio.Future[None]] = set()

    def note(self, programs: LeftBehind, **about: str) -> None:
        """Keep what a command left; ``about`` are the other fields of :class:`Left`."""
        about["command"] = about["command"][:MAX_COMMAND]
        left = Left(programs, **about)
        self._all[left.id] = left
        asyncio.get_running_loop().call_later(_TELL_AFTER_SECONDS, self._tell, left)

    def _tell(self, left: Left) -> None:
        if not left.programs.runs():
            return
        logger.info("A command left something running", tool=left.tool, left=left.id)
        if self._disk is not None:
            writing = asyncio.ensure_future(asyncio.to_thread(self._keep, left))
            self._writing.add(writing)
            writing.add_done_callback(self._writing.discard)

    def _keep(self, left: Left) -> None:
        self._disk.keep(left.to_dict(), left.programs.traces())

    async def look_earlier(self) -> None:
        """Take in what an earlier KT left; it is looked for once."""
        if self._disk is None:
            return
        if self._earlier is None:
            looking = asyncio.to_thread(self._disk.earlier)
            self._earlier = asyncio.ensure_future(looking)
            self._earlier.add_done_callback(self._take)
        await asyncio.shield(self._earlier)

    def _take(self, looked: asyncio.Future[list[Kept]]) -> None:
        for one in looked.result():
            left = Left(one.programs, **one.about)
            self._all[left.id] = left
            logger.info("An earlier KT left something running", left=left.id)

    def running(self) -> list[Left]:
        """What still runs, the oldest first."""
        for id in [id for id, one in self._all.items() if not one.programs.runs()]:
            del self._all[id]
            if self._disk is not None:
                self._disk.forget(id)
        return sorted(self._all.values(), key=lambda one: one.since)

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
