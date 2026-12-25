"""The terminal in which a program on the phone asks for its login.

The program is as its maker made it, and the user signs in to it. KT shows what it writes
and carries what is typed; it looks for no login in either and keeps what is typed nowhere.
"""

import asyncio
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from starlette.websockets import WebSocket

from kohakuterrarium.studio.attach.bridge import next_frame
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

pty_session = deferred("kohakuterrarium.studio.node.attach.pty.posix:pty_session")

logger = get_logger(__name__)

MINUTES = 30
_MOST_CHARS = 60_000
_CLOSED = None
# What a terminal answers to questions of the program.
_BY_ITSELF = re.compile(r"\x1b(?!\[200~)")


class SignInWindow:
    """One run of the command ``line``; ``done`` is called when it ended well.

    The program goes on while no page shows it, because the user leaves for the browser
    and the phone may put the page to sleep.
    """

    def __init__(self, line: str, done: Callable[[], None]) -> None:
        self._line = line.split()
        self._done = done
        self._task: asyncio.Task | None = None
        self._typed: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._pages: set[asyncio.Queue[dict[str, Any] | None]] = set()
        # What it wrote before the user typed, for a page that comes back.
        self._before = ""
        self._touched = False

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def begin(self) -> None:
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        """End the program."""
        if self.running:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    async def show(self, client: WebSocket) -> None:
        """Show the program to ``client`` until it ends or the client leaves."""
        page: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
        self._pages.add(page)
        if self._before:
            page.put_nowait({"type": "output", "data": self._before})
        ways = [
            asyncio.create_task(self._write(client, page)),
            asyncio.create_task(self._read(client)),
        ]
        try:
            await asyncio.wait(ways, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for way in ways:
                way.cancel()
            await asyncio.gather(*ways, return_exceptions=True)
            self._pages.discard(page)

    async def _write(self, client: WebSocket, page: asyncio.Queue) -> None:
        while (frame := await page.get()) is not _CLOSED:
            await client.send_json(frame)

    async def _read(self, client: WebSocket) -> None:
        while True:
            frame = await next_frame(client)
            if frame.get("type") == "input" and not _BY_ITSELF.match(
                str(frame.get("data"))
            ):
                self._touched = True
            self._typed.put_nowait(frame)

    def _tell(self, frame: dict[str, Any] | None) -> None:
        for page in self._pages:
            page.put_nowait(frame)

    async def _run(self) -> None:
        code = None
        try:
            session = pty_session(self, str(Path.home()), self._line)
            code = await asyncio.wait_for(session, MINUTES * 60)
        except asyncio.TimeoutError:
            logger.info("nobody signed in", program=self._line[0])
        except OSError as error:
            self._tell({"type": "error", "data": str(error)})
        finally:
            if code == 0:
                self._done()
            self._before = ""
            self._typed = asyncio.Queue()
            self._tell({"type": "ended", "code": code})
            self._tell(_CLOSED)

    # What ``pty_session`` uses of a websocket.

    async def send_json(self, frame: dict[str, Any]) -> None:
        if not self._touched and len(self._before) < _MOST_CHARS:
            self._before += frame.get("data", "")
        self._tell(frame)

    async def receive_text(self) -> str:
        return json.dumps(await self._typed.get())


__all__ = ["SignInWindow"]
