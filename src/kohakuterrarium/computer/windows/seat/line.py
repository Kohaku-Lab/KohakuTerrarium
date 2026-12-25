"""The line from KohakuTerrarium to its program in the seat: a named pipe of this user."""

import asyncio
import ctypes
from ctypes import wintypes

from kohakuterrarium.computer.errors import PlaceBusyError, PlaceUnavailableError
from kohakuterrarium.computer.shared.connection import LINE_BYTES

# While another KohakuTerrarium has the line, Windows lets a caller wait without end.
BUSY_S = 3.0
IN_USE = "another KohakuTerrarium on this computer uses the second seat now"


def name_for(session: int) -> str:
    """The pipe of the seat with this session number."""
    return rf"\\.\pipe\kt-second-seat-{session}"


class SeatLine(asyncio.StreamReaderProtocol):
    """The open line, in the form of the process a ``HandConnection`` talks to."""

    def __init__(self) -> None:
        self.stdout = asyncio.StreamReader(limit=LINE_BYTES)
        super().__init__(self.stdout)
        # what the program says beside its answers stays in the seat
        self.stderr = asyncio.StreamReader()
        self.stderr.feed_eof()
        self.stdin: asyncio.StreamWriter | None = None
        self.returncode: int | None = None
        self._ended = asyncio.Event()

    @classmethod
    async def open(cls, session: int) -> "SeatLine":
        """Open the line to the program of a seat; ``FileNotFoundError`` without one."""
        loop, line = asyncio.get_running_loop(), cls()
        try:
            transport, _ = await asyncio.wait_for(
                loop.create_pipe_connection(lambda: line, name_for(session)), BUSY_S
            )
        except asyncio.TimeoutError:
            raise PlaceBusyError(IN_USE) from None
        owner = session_of_server(transport.get_extra_info("pipe").fileno())
        if owner != session:
            transport.abort()
            raise PlaceUnavailableError(
                f"a program outside the second seat answers for it (session {owner})"
            )
        line.stdin = asyncio.StreamWriter(transport, line, line.stdout, loop)
        return line

    def connection_lost(self, exc: Exception | None) -> None:
        super().connection_lost(exc)
        self.returncode = 0
        self._ended.set()

    async def wait(self) -> int:
        await self._ended.wait()
        return 0

    def kill(self) -> None:
        self.stdin.transport.abort()


def session_of_server(pipe: int) -> int:
    """The Windows session of the program that offers this pipe."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetNamedPipeServerSessionId.argtypes = [
        *(wintypes.HANDLE, ctypes.POINTER(wintypes.ULONG)),
    ]
    session = wintypes.ULONG()
    if not kernel.GetNamedPipeServerSessionId(pipe, ctypes.byref(session)):
        raise ctypes.WinError(ctypes.get_last_error())
    return session.value
