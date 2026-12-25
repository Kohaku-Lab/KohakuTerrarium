"""The end of an interactive session: what is still being ended is said, nothing else is."""

import asyncio
import contextlib

from kohakuterrarium.cli.words import say
from kohakuterrarium.terminal.ktui.logs.logtail import LogTail
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# An end shorter than this is silent.
SAID_AFTER = 1.0


class Leaving:
    """From :meth:`begin` on, warnings and programs write to the log instead of the
    terminal. Enter it outside the engine, so that it lasts until that has ended."""

    def __init__(self) -> None:
        self._tail = LogTail()
        self._notice: asyncio.Task | None = None

    async def __aenter__(self) -> "Leaving":
        return self

    def begin(self) -> None:
        self._tail.capture(prints=False, own=False)
        self._notice = asyncio.create_task(self._tell())

    async def _tell(self) -> None:
        await asyncio.sleep(SAID_AFTER)
        print(say("Ending what is still running…"), flush=True)

    async def __aexit__(self, *_exc: object) -> None:
        if self._notice is None:
            return
        self._notice.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._notice
        self._tail.give_back()
        for line in self._tail.lines:
            logger.info("Said while leaving", line=line)
