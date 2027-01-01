"""The worker's side of a line that its host opens: the worker waits at a socket file.

Whoever brings the line to this computer connects to that file. Its folder is open to the
user of the worker alone, and nothing listens on a port. A note in the worker's folder says
where the file is, on which computer, and that the worker is alive.
"""

import asyncio
import os
import shutil
import stat
import tempfile
import time
from functools import partial
from pathlib import Path

from kohakuterrarium.laboratory._internal.protocol import LAB_PROTOCOL_VERSION
from kohakuterrarium.laboratory._internal.transport.base import (
    Connection,
    ConnectionRefused,
    Server,
)
from kohakuterrarium.laboratory._internal.transport.framed import FramedConnection
from kohakuterrarium.laboratory.pairing.meeting import END, NOTE
from kohakuterrarium.utils.process.claim import (
    COUNT_SECONDS,
    Claim,
    Held,
    held,
    read_claim,
)
from kohakuterrarium.utils.logging import get_logger

_PIECE = 256 * 1024
_PREFIX = "kt-"
_MOST_MISSED = 3
# A line that came is taken within this time, unless nobody here wants one.
_TAKEN_SECONDS = 5.0
# The path of a socket has about 100 signs at most.
_MOST_OF_A_PATH = 80

logger = get_logger(__name__)


class _SocketPipe:
    def __init__(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self._reader, self._writer = reader, writer

    async def read(self) -> bytes:
        return await self._reader.read(_PIECE)

    async def write(self, data: bytes) -> None:
        if self._writer.is_closing():
            raise ConnectionResetError("the other end is gone")
        self._writer.write(data)
        await self._writer.drain()

    async def close(self) -> None:
        self._writer.close()


class MeetingTransport:
    """Connections that somebody brings to the socket file of the worker in ``home``."""

    crosses_machines = True

    def __init__(self, home: Path) -> None:
        self._home = Path(home)
        self._claim = Claim(self._home / NOTE)
        # How often in a row the note was not there.
        self._missed = 0
        self._folder: Path | None = None
        self._server: asyncio.Server | None = None
        self._coming: asyncio.Queue[FramedConnection] = asyncio.Queue()
        self._now: FramedConnection | None = None
        self._alive: asyncio.Task[None] | None = None
        # Set when somebody asks for the end of this worker.
        self.over = asyncio.Event()
        # When the last line came, by the clock of this process.
        self._came_at = -_TAKEN_SECONDS
        # Whether nobody is let in any more.
        self._is_shut = False

    async def serve(self, addr: str) -> Server:
        raise NotImplementedError("a worker does not listen for others")

    async def connect(self, addr: str) -> Connection:
        """The next line that is brought here; waits for it."""
        if self._server is None:
            try:
                await self._open()
            except OSError as exc:
                raise ConnectionRefused(f"no socket file here: {exc}") from exc
        self._now = None
        while True:
            conn = await self._coming.get()
            # Of several that came meanwhile the last one is alive.
            if self._coming.empty() and conn.is_alive:
                self._now = conn
                return conn
            await conn.close()

    @property
    def is_met(self) -> bool:
        """Whether a line of the host is here now."""
        is_new = time.monotonic() - self._came_at < _TAKEN_SECONDS
        return is_new or self._now is not None and self._now.is_alive

    def shut(self) -> None:
        """Let nobody in any more; a line that is here stays."""
        self._is_shut = True
        if self._server is not None:
            self._server.close()

    async def tell_end(self) -> None:
        """Say in the note that this worker ends: a host waits for that and starts another."""
        self.shut()
        try:
            # No host can serve a laboratory without a version.
            await asyncio.to_thread(partial(self._claim.renew, laboratory=""))
        except (OSError, ValueError, KeyError) as exc:
            logger.warning("the note does not say that it ends", error=str(exc))

    async def close(self) -> None:
        """Wait for nobody any more, and leave no file."""
        if self._alive is not None:
            self._alive.cancel()
            await asyncio.gather(self._alive, return_exceptions=True)
        if self._folder is not None:
            await self._leave_folder()
            await asyncio.to_thread(self._claim.release)

    async def _open(self) -> None:
        await asyncio.to_thread(self._clear_after_former)
        await self._listen()
        (self._home / END).unlink(missing_ok=True)
        facts = {"socket": self._socket, "laboratory": LAB_PROTOCOL_VERSION}
        await asyncio.to_thread(partial(self._claim.take, **facts))
        self._alive = asyncio.create_task(self._show_alive())

    async def _listen(self) -> None:
        """Wait at a new socket file, in the first place that takes one."""
        why: OSError | None = None
        for place in _places():
            try:
                folder = await asyncio.to_thread(_own_folder, place)
            except OSError as exc:
                why = exc
                continue
            path = folder / "s"
            try:
                self._server = await asyncio.start_unix_server(self._came, path)
            except OSError as exc:
                why = exc
                await asyncio.to_thread(_remove, folder)
                continue
            self._folder = folder
            logger.info("waiting for the host at a socket file", path=str(path))
            return
        raise why or FileNotFoundError("no folder for a socket file")

    async def _leave_folder(self) -> None:
        self._server.close()
        await asyncio.to_thread(_remove, self._folder)

    @property
    def _socket(self) -> str:
        return str(self._folder / "s")

    def _clear_after_former(self) -> None:
        """Take away the folder of a worker here that was killed."""
        note = read_claim(self._home / NOTE)
        folder = Path(note.get("socket") or "/").parent
        if held(note) is Held.NOBODY and folder.name.startswith(_PREFIX):
            _remove(folder)

    async def _came(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        if self._is_shut:
            writer.close()
            return
        conn = FramedConnection(_SocketPipe(reader, writer), "socket", trusted=True)
        self._coming.put_nowait(conn)
        self._came_at = time.monotonic()
        if self._now is not None:
            # Its other end is gone, or the host would not have come again.
            await self._now.close()

    async def _show_alive(self) -> None:
        while True:
            await asyncio.sleep(COUNT_SECONDS)
            try:
                there = await asyncio.to_thread(os.path.exists, self._socket)
                if not there and not self._is_shut:
                    # Something cleaned up there, such as the end of the last login.
                    await self._leave_folder()
                    await self._listen()
                if not await asyncio.to_thread(self._is_wanted):
                    self.over.set()
                    return
            except (OSError, ValueError, KeyError) as exc:
                logger.warning("the note of the worker is not renewed", error=str(exc))

    def _is_wanted(self) -> bool:
        """Count on in the note, unless somebody wants the end, started a worker on
        another computer, or deleted this one; a share may be gone for a moment."""
        if (self._home / END).exists():
            return False
        try:
            is_mine = self._claim.renew(socket=self._socket)
        except FileNotFoundError:
            self._missed += 1
            return self._missed < _MOST_MISSED
        self._missed = 0
        return is_mine


def _places() -> list[str]:
    """The folders of this computer that may take a socket file.

    That of the login comes late: it is gone with the last login, and then the line.
    """
    named = [tempfile.gettempdir(), "/tmp", os.environ.get("XDG_RUNTIME_DIR", "")]
    named.append("/var/tmp")
    return [one for one in dict.fromkeys(named) if one and len(one) < _MOST_OF_A_PATH]


def _remove(folder: Path | None) -> None:
    if folder is not None:
        shutil.rmtree(folder, ignore_errors=True)


def _own_folder(place: str) -> Path:
    """A new folder in ``place`` that nobody else can open; raises ``OSError``."""
    folder = Path(tempfile.mkdtemp(prefix=_PREFIX, dir=place))
    found = folder.lstat()
    if found.st_uid != os.getuid() or stat.S_IMODE(found.st_mode) & 0o077:
        folder.rmdir()
        raise PermissionError(f"others can open what is made in {place}")
    return folder


__all__ = ["MeetingTransport"]
