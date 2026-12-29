"""Implement Laboratory framed transport over binary WebSocket messages."""

import asyncio
import ipaddress
from typing import Any

from websockets.asyncio.client import (
    ClientConnection as _WSClientConnection,
    connect as _ws_connect,
)
from websockets.asyncio.server import (
    ServerConnection as _WSServerConnection,
    serve as _ws_serve,
)
from websockets.exceptions import (
    ConnectionClosed as _WSConnectionClosed,
    InvalidHandshake,
    InvalidURI,
)

from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.laboratory._internal.transport.base import (
    Connection,
    ConnectionClosed,
    ConnectionRefused,
    Server,
)
from kohakuterrarium.utils.timing.clock import awake
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network.listening import keep_listening

to_socket = deferred("kohakuterrarium.utils.outside.sockets:to_socket")

_log = get_logger(__name__)

# Session transfer and deployment frames exceed the library's 1 MiB default;
# retain a finite ceiling to bound malformed or pathological messages.
LAB_WS_MAX_SIZE = 64 * 1024 * 1024

# What somebody who did not say yet who it is may send in all, as it came and unpacked.
MOST_OF_A_STRANGER = 64 * 1024
# So much of it is unpacked at a time; it can grow a thousandfold.
STRANGERS_PIECE = 1024

# Each end pings this often, so that the other hears it while it sends nothing.
PING_SECONDS = 20.0
# An end that hears nothing at all for this long takes the connection for lost.
SILENCE_SECONDS = 40.0
# How long a closing end waits for the goodbye of the other one: when all it sent has
# left this process, and while some of it has not.
GOODBYE_SECONDS = 2.0
UNSENT_SECONDS = 10.0


def _parse_bind_addr(addr: str) -> tuple[str, int]:
    """Parse a ``host:port`` bind address. Trailing ``/path`` is ignored."""
    if ":" not in addr:
        raise ValueError(f"invalid bind addr (need host:port): {addr!r}")
    head, _, tail = addr.rpartition(":")
    # The system takes an IPv6 address without the brackets that a URL has.
    host = head.strip("[]")
    port_str = tail.split("/", 1)[0]
    try:
        port = int(port_str)
    except ValueError as exc:
        raise ValueError(f"invalid port in addr {addr!r}: {exc}") from exc
    return host, port


def on_one_computer(local: str, peer: str) -> bool:
    """Whether a connection between these addresses never leaves the computer."""
    if local == peer:
        return True
    try:
        return ipaddress.ip_address(peer).is_loopback
    except ValueError:
        return False


class _Heard:
    """Notes when bytes arrive on a connection, also those of a part."""

    heard_at = 0.0

    def data_received(self, data: bytes) -> None:
        self.heard_at = awake()
        super().data_received(data)


def limit_messages(protocol: Any, most: int | None) -> None:
    """Have a protocol of ``websockets`` take no message that is longer unpacked."""
    # The name in version 15, and since then.
    for name in ("max_size", "max_message_size"):
        if hasattr(protocol, name):
            setattr(protocol, name, most)


class _HeardByServer(_Heard, _WSServerConnection):
    """Cuts off a stranger who sends more than it takes to say who it is."""

    _is_stranger = True
    _came = 0

    def data_received(self, data: bytes) -> None:
        start = 0
        while self._is_stranger and start < len(data):
            piece = data[start : start + STRANGERS_PIECE]
            start += len(piece)
            self._came += len(piece)
            super().data_received(piece)
            if self._came > MOST_OF_A_STRANGER:
                self.transport.abort()
                return
        if not self._is_stranger:
            super().data_received(data[start:])

    def process_event(self, event: Any) -> None:
        self._came += len(getattr(event, "data", b""))
        super().process_event(event)

    def trust(self) -> None:
        self._is_stranger = False
        limit_messages(self.protocol, LAB_WS_MAX_SIZE)


class _HeardByClient(_Heard, _WSClientConnection):
    pass


class WebSocketConnection:
    """Adapt one WebSocket connection to the framed transport protocol."""

    def __init__(self, ws, name: str = "ws") -> None:
        self._ws = ws
        self._name = name
        self._closed_event = asyncio.Event()

    @property
    def is_alive(self) -> bool:
        return not self._closed_event.is_set()

    @property
    def heard_at(self) -> float:
        return self._ws.heard_at

    @property
    def is_private(self) -> bool:
        if self._ws.transport.get_extra_info("ssl_object") is not None:
            return True
        ends = self._ws.local_address, self._ws.remote_address
        return all(ends) and on_one_computer(ends[0][0], ends[1][0])

    def trust(self) -> None:
        if isinstance(self._ws, _HeardByServer):
            self._ws.trust()

    async def send_frame(self, data: bytes) -> None:
        if self._closed_event.is_set():
            raise ConnectionClosed(f"{self._name}: closed")
        try:
            await self._ws.send(data)
        except _WSConnectionClosed as exc:
            self._closed_event.set()
            raise ConnectionClosed(f"{self._name}: {exc}") from exc

    async def recv_frame(self) -> bytes:
        if self._closed_event.is_set():
            raise ConnectionClosed(f"{self._name}: closed")
        try:
            msg = await self._next_message()
        except _WSConnectionClosed as exc:
            self._closed_event.set()
            raise ConnectionClosed(f"{self._name}: {exc}") from exc
        if isinstance(msg, str):
            return msg.encode("utf-8")
        return bytes(msg)

    async def _next_message(self):
        while True:
            left = self.heard_at + SILENCE_SECONDS - awake()
            # Messages that wait here are taken even after a long silence.
            try:
                return await asyncio.wait_for(self._ws.recv(), max(left, 1.0))
            except asyncio.TimeoutError:
                if self.heard_at + SILENCE_SECONDS <= awake():
                    raise ConnectionClosed(
                        f"{self._name}: nothing heard for {SILENCE_SECONDS:g} s"
                    ) from None

    async def close(self) -> None:
        if self._closed_event.is_set():
            return
        self._closed_event.set()
        unsent = self._ws.transport.get_write_buffer_size()
        try:
            await asyncio.wait_for(
                self._ws.close(), UNSENT_SECONDS if unsent else GOODBYE_SECONDS
            )
        except asyncio.TimeoutError:
            self._ws.transport.abort()
        except Exception:
            # Closing is idempotent from the transport caller's perspective.
            pass
        _log.debug("ws connection closed", addr_label=self._name)


class WebSocketServer:
    """Bridge WebSocket connection handlers into the server accept iterator."""

    def __init__(self) -> None:
        self._accept_queue: "asyncio.Queue[WebSocketConnection | None]" = (
            asyncio.Queue()
        )
        self._ws_server = None
        self._closed = False
        self._shutdown_event = asyncio.Event()
        self._addr_label = "ws-server"

    @property
    def local_addr(self) -> tuple[str, int] | None:
        """The (host, port) tuple of the listening socket, or ``None`` if not bound."""
        if self._ws_server is None:
            return None
        sockets = self._ws_server.sockets
        if not sockets:
            return None
        sockname = sockets[0].getsockname()
        return (sockname[0], sockname[1])

    async def connections(self):
        while True:
            conn = await self._accept_queue.get()
            if conn is None:
                return
            yield conn

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        # Wake connection handlers before waiting for server closure.
        self._shutdown_event.set()
        if self._ws_server is not None:
            self._ws_server.close()
            try:
                await self._ws_server.wait_closed()
            except Exception:
                pass
        await self._accept_queue.put(None)


class WebSocketTransport:
    """Create WebSocket servers from bind addresses and clients from URLs."""

    crosses_machines = True

    async def serve(self, addr: str) -> Server:
        host, port = _parse_bind_addr(addr)
        server = WebSocketServer()
        server._addr_label = f"ws-server:{addr}"

        async def handler(ws):
            try:
                peer = getattr(ws, "remote_address", None)
            except Exception:
                peer = None
            _log.debug(
                "ws connection accepted",
                bind_addr=addr,
                peer=str(peer) if peer else "unknown",
            )
            conn = WebSocketConnection(ws, name=f"ws-server:{addr}")
            await server._accept_queue.put(conn)
            # The handler must remain alive or websockets closes its socket.
            close_wait = asyncio.create_task(conn._closed_event.wait())
            shutdown_wait = asyncio.create_task(server._shutdown_event.wait())
            try:
                await asyncio.wait(
                    [close_wait, shutdown_wait],
                    return_when=asyncio.FIRST_COMPLETED,
                )
            finally:
                close_wait.cancel()
                shutdown_wait.cancel()
                if not conn._closed_event.is_set():
                    await conn.close()

        keep_listening()
        server._ws_server = await _ws_serve(
            handler,
            host,
            port,
            max_size=MOST_OF_A_STRANGER,
            create_connection=_HeardByServer,
            ping_interval=PING_SECONDS,
            # The answer to a ping waits behind a long message; heard_at judges.
            ping_timeout=None,
        )
        local = None
        try:
            sockets = server._ws_server.sockets
            if sockets:
                local = sockets[0].getsockname()
        except Exception:
            pass
        _log.info(
            "ws server listening",
            bind_addr=addr,
            local=str(local) if local else None,
        )
        return server

    async def connect(self, addr: str) -> Connection:
        try:
            ws = await _ws_connect(
                addr,
                max_size=LAB_WS_MAX_SIZE,
                ping_interval=PING_SECONDS,
                ping_timeout=None,
                **await to_socket(addr, _HeardByClient),
            )
        except (OSError, InvalidURI, InvalidHandshake) as exc:
            _log.debug("ws connect failed", addr=addr, error=str(exc))
            raise ConnectionRefused(f"could not connect to {addr}: {exc}") from exc
        _log.debug("ws client connected", addr=addr)
        return WebSocketConnection(ws, name=f"ws-client:{addr}")


__all__ = [
    "MOST_OF_A_STRANGER",
    "STRANGERS_PIECE",
    "WebSocketConnection",
    "WebSocketServer",
    "WebSocketTransport",
    "limit_messages",
]
