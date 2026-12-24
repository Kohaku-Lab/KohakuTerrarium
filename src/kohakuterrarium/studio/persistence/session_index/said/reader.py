"""Reads what was said in the saved sessions while nobody waits for a search."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

from kohakuterrarium.studio.persistence.session_index import ready_indexes
from kohakuterrarium.studio.persistence.session_index.joined import JoinedIndex
from kohakuterrarium.studio.persistence.session_index.said.collect import (
    due_files,
    read_on,
)
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How long it reads at a time, and how many times as long it rests after that:
# while nothing else happens, and while something does.
SLICE_SECONDS = 0.2
REST = 1.0
REST_BUSY = 14.0
# Between two looks whether there is something new to read, and until the first one.
AGAIN_SECONDS = 60.0
START_SECONDS = 5.0


class SaidReader:
    """Reads one session file at a time, a little of it at once, in a thread.

    How far it came is kept in the index, so the next start goes on there. ``busy`` tells
    whether a creature works or somebody asks the server for something.
    """

    def __init__(self, busy: Callable[[], Awaitable[bool]]) -> None:
        self._busy = busy
        self._stopping = asyncio.Event()
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        """Begin to read."""
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        """End after the piece that is being read; the files are closed then."""
        self._stopping.set()
        if self._task is not None:
            await self._task

    async def _run(self) -> None:
        await self._rest(START_SECONDS)
        while not self._stopping.is_set():
            try:
                await self._round()
            except Exception as exc:  # noqa: BLE001 - a search reads the rest itself
                logger.warning(
                    "Words are not read ahead", error=str(exc), exc_info=True
                )
            await self._rest(AGAIN_SECONDS)

    async def _round(self) -> None:
        """Read every session file that has something new."""
        for index in ready_indexes():
            if self._stopping.is_set():
                return
            for _, row in await asyncio.to_thread(
                due_files, JoinedIndex((index, None))
            ):
                await self._read(index, row)

    async def _read(self, index: SessionIndex, row: dict[str, Any]) -> None:
        whole = False
        while not whole and not self._stopping.is_set():
            began = time.monotonic()
            whole = await asyncio.to_thread(
                read_on, index, row, until=began + SLICE_SECONDS
            )
            spent = time.monotonic() - began
            await self._rest(spent * (REST_BUSY if await self._busy() else REST))

    async def _rest(self, seconds: float) -> None:
        try:
            await asyncio.wait_for(self._stopping.wait(), seconds)
        except asyncio.TimeoutError:
            pass


__all__ = ["SaidReader"]
