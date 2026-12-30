"""The worker's side of a line that its host opens: the worker waits at a socket file.

Whoever brings the line to this computer connects to that file. Its folder is open to the
user of the worker alone, and nothing listens on a port. A note in the worker's folder says
where the file is, on which computer, and that the worker is alive.
"""

import asyncio
import os
import platform
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.laboratory._internal.protocol import LAB_PROTOCOL_VERSION
from kohakuterrarium.laboratory._internal.transport.base import (
    Connection,
    ConnectionRefused,
    Server,
)
from kohakuterrarium.laboratory._internal.transport.framed import FramedConnection
from kohakuterrarium.laboratory.pairing.meeting import (
    ALIVE_SECONDS,
    END,
    NOTE,
    read_note,
)
from kohakuterrarium.utils.file.atomic import write_json
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.process.identity import identity
from kohakuterrarium.utils.timing.clock import awake

_PIECE = 256 * 1024
_PREFIX = "kt-"

logger = get_logger(__name__)


class _SocketPipe:
    def __init__(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self._reader, self._writer = reader, writer

    async def read(self) -> bytes:
        return await self._reader.read(_PIECE)

    async def write(self, data: bytes) -> None:
        self._writer.write(data)
        await self._writer.drain()

    async def close(self) -> None:
        self._writer.close()


class MeetingTransport:
    """Connections that somebody brings to the socket file of the worker in ``home``."""

    crosses_machines = True

    def __init__(self, home: Path) -> None:
        self._home = Path(home)
        self._note = self._home / NOTE
        self._folder: Path | None = None
        self._server: asyncio.Server | None = None
        self._coming: asyncio.Queue[FramedConnection] = asyncio.Queue()
        self._now: FramedConnection | None = None
        self._alive: asyncio.Task[None] | None = None
        self._parted_at = awake()
        # Set when somebody asks for the end of this worker.
        self.over = asyncio.Event()

    async def serve(self, addr: str) -> Server:
        raise NotImplementedError("a worker does not listen for others")

    async def connect(self, addr: str) -> Connection:
        """The next line that is brought here; waits for it."""
        if self._server is None:
            try:
                await self._open()
            except OSError as exc:
                raise ConnectionRefused(f"no socket file here: {exc}") from exc
        if self._now is not None:
            self._now, self._parted_at = None, awake()
        while True:
            conn = await self._coming.get()
            # Of several that came meanwhile the last one is alive.
            if self._coming.empty() and conn.is_alive:
                self._now = conn
                return conn
            await conn.close()

    def away_for(self) -> float:
        """For how many seconds, sleep not counted, there was no line."""
        if self._now is not None and self._now.is_alive:
            return 0.0
        return awake() - self._parted_at

    async def close(self) -> None:
        """Wait for nobody any more, and leave no file."""
        if self._alive is not None:
            self._alive.cancel()
            await asyncio.gather(self._alive, return_exceptions=True)
        if self._server is not None:
            self._server.close()
        if self._folder is not None:
            await asyncio.to_thread(shutil.rmtree, self._folder, True)
            self._note.unlink(missing_ok=True)

    async def _open(self) -> None:
        # The home may lie on a share that takes no sockets, and its path be too long.
        await asyncio.to_thread(self._clear_after_former)
        self._folder = Path(tempfile.mkdtemp(prefix=_PREFIX, dir=_short_folder()))
        path = self._folder / "s"
        self._server = await asyncio.start_unix_server(self._came, path)
        pid = os.getpid()
        note = {
            "socket": str(path),
            "host": platform.node(),
            "pid": pid,
            "process": identity(pid) or "",
            "since": time.time(),
            "laboratory": LAB_PROTOCOL_VERSION,
        }
        (self._home / END).unlink(missing_ok=True)
        await asyncio.to_thread(write_json, self._note, note)
        logger.info("waiting for the host at a socket file", path=str(path))
        self._alive = asyncio.create_task(self._show_alive(note))

    def _clear_after_former(self) -> None:
        """Take away the folder of a worker here that was killed."""
        note = read_note(self._home)
        folder = Path(note.get("socket") or "/").parent
        if note.get("host") == platform.node() and folder.name.startswith(_PREFIX):
            shutil.rmtree(folder, ignore_errors=True)

    async def _came(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        conn = FramedConnection(_SocketPipe(reader, writer), "socket", trusted=True)
        self._coming.put_nowait(conn)
        if self._now is not None:
            # Its other end is gone, or the host would not have come again.
            await self._now.close()

    async def _show_alive(self, note: dict[str, Any]) -> None:
        while True:
            await asyncio.sleep(ALIVE_SECONDS)
            if self._now is not None and self._now.is_alive:
                self._parted_at = awake()
            try:
                await asyncio.to_thread(self._look, note)
            except OSError as exc:
                logger.warning("the note of the worker is not renewed", error=str(exc))

    def _look(self, note: dict[str, Any]) -> None:
        if (self._home / END).exists():
            self.over.set()
        elif self._home.is_dir():
            write_json(self._note, note)
        else:
            # The user has deleted this worker.
            self.over.set()


def _short_folder() -> str:
    """A folder of this computer for a socket, whose path may have 100 signs."""
    named = tempfile.gettempdir()
    return named if len(named) < 60 else "/tmp"


__all__ = ["MeetingTransport"]
