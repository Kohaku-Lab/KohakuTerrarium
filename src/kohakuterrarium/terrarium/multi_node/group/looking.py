"""List the creatures again while a connected machine has something left to do.

What is noted for a machine is done after a list of its creatures. Pages ask for lists,
and this does when none is open.
"""

import asyncio
from typing import TYPE_CHECKING

from kohakuterrarium.terrarium.multi_node.away.left_behind import is_due
from kohakuterrarium.terrarium.multi_node.record import is_being_resumed, record_of
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)

RETRY_SECONDS = 5.0
# What fails again and again is tried so seldom in the end.
SELDOM_SECONDS = 60.0


class LooksAgain:
    """Asks for the lists: at once for a new note, and later for what is left."""

    def __init__(self, service: "MultiNodeTerrariumService") -> None:
        self._service = service
        self._news = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        for notes in record_of(service).notes:
            notes.on_add = self.now

    def now(self) -> None:
        """Look at once: something was noted, perhaps for a machine that just came."""
        self._news.set()
        self.later()

    def later(self) -> None:
        """Look again in a while, unless nothing is left by then."""
        if self._task is not None and not self._task.done():
            return
        try:
            self._task = asyncio.get_running_loop().create_task(self._run())
        except RuntimeError:
            logger.debug("nobody looks without a running loop")

    async def close(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    async def _run(self) -> None:
        wait = RETRY_SECONDS
        while True:
            try:
                await asyncio.wait_for(self._news.wait(), wait)
                wait = RETRY_SECONDS
            except asyncio.TimeoutError:
                wait = min(wait * 2, SELDOM_SECONDS)
            self._news.clear()
            if not self.is_left():
                return
            try:
                await self._service.list_creatures()
                await self._service.group.kin.settled()
            except Exception as exc:  # noqa: BLE001 - it looks again later
                logger.info("creatures not listed", error=str(exc))

    def is_left(self) -> bool:
        """Whether a connected machine has something to do, or may have."""
        service, record = self._service, record_of(self._service)
        noted = [note for notes in record.notes for note in notes.everything()]
        if noted or record.heirs:
            known = record.listed - set(service.unanswered_nodes())
            if not known.issuperset(service.connected_nodes()):
                return True
            if any(is_being_resumed(service, note.graph_id) for note in noted):
                return True
        return is_due(service) or service.group.kin.is_behind()


__all__ = ["LooksAgain"]
