"""Transport between processes of one computer: frames over a loopback socket."""

import asyncio
from collections.abc import AsyncIterator

from kohakuterrarium.laboratory._internal.transport.base import (
    AddressInUse,
    Connection,
    ConnectionClosed,
    ConnectionRefused,
    Server,
)
from kohakuterrarium.utils.network.listening import keep_listening
from kohakuterrarium.utils.network.local_port import open_local
from kohakuterrarium.utils.timing.clock import awake

LOOPBACK = "127.0.0.1"

# A frame is its length in this many bytes, then its content.
_LENGTH_BYTES = 8
_READ_AHEAD_BYTES = 4 * 1024 * 1024


class LoopbackConnection:
    """One socket between two processes of this computer."""

    is_private = True

    def __init__(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self._reader = reader
        self._writer = writer
        self._closed = False
        self._heard_at = 0.0

    @property
    def is_alive(self) -> bool:
        return not self._closed and not self._reader.at_eof()

    @property
    def heard_at(self) -> float:
        return self._heard_at

    def trust(self) -> None:
        """Only processes of this computer come here, which were never limited."""

    async def send_frame(self, data: bytes) -> None:
        if self._closed or self._writer.is_closing():
            raise ConnectionClosed("the connection is closed")
        try:
            # In one piece, so that a short frame wakes the other process once.
            self._writer.write(len(data).to_bytes(_LENGTH_BYTES, "big") + data)
            await self._writer.drain()
        except OSError as exc:
            raise ConnectionClosed(str(exc)) from exc

    async def recv_frame(self) -> bytes:
        if self._closed:
            raise ConnectionClosed("the connection is closed")
        try:
            head = await self._reader.readexactly(_LENGTH_BYTES)
            data = await self._reader.readexactly(int.from_bytes(head, "big"))
        except (asyncio.IncompleteReadError, OSError) as exc:
            raise ConnectionClosed("the other process closed") from exc
        self._heard_at = awake()
        return data

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._writer.close()
        try:
            await self._writer.wait_closed()
        except OSError:
            pass


class LoopbackServer:
    """Accepts processes of this computer at a port of its own."""

    def __init__(self) -> None:
        self._waiting: asyncio.Queue[LoopbackConnection | None] = asyncio.Queue()
        self._server: asyncio.Server | None = None

    async def listen(self, port: int) -> None:
        keep_listening()
        try:
            self._server = await asyncio.start_server(
                self._arrived, LOOPBACK, port, limit=_READ_AHEAD_BYTES
            )
        except OSError as exc:
            raise AddressInUse(f"port {port} is taken: {exc}") from exc

    @property
    def port(self) -> int:
        """The port it listens at, chosen by the system when 0 was asked for."""
        return self._server.sockets[0].getsockname()[1]

    async def _arrived(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self._waiting.put_nowait(LoopbackConnection(reader, writer))

    async def connections(self) -> AsyncIterator[Connection]:
        while (conn := await self._waiting.get()) is not None:
            yield conn

    async def close(self) -> None:
        if self._server is None or not self._server.is_serving():
            return
        # Not ``wait_closed``: that waits for the connections as well.
        self._server.close()
        self._waiting.put_nowait(None)


class LoopbackTransport:
    """Listens and connects on this computer only; addresses are ``host:port``."""

    crosses_machines = False

    async def serve(self, addr: str) -> Server:
        server = LoopbackServer()
        await server.listen(int(addr.rpartition(":")[2]))
        return server

    async def connect(self, addr: str) -> Connection:
        port = int(addr.rpartition(":")[2])
        try:
            reader, writer = await open_local(port, limit=_READ_AHEAD_BYTES)
        except OSError as exc:
            raise ConnectionRefused(f"nobody listens at port {port}") from exc
        return LoopbackConnection(reader, writer)


__all__ = ["LOOPBACK", "LoopbackConnection", "LoopbackServer", "LoopbackTransport"]
