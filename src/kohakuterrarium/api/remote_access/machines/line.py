"""The WebSocket of a machine at the entrance, as a connection of the laboratory."""

import asyncio
from contextlib import suppress

from starlette.types import Receive, Scope, Send

from kohakuterrarium.hosting.page_socket import SOCKET
from kohakuterrarium.laboratory._internal.transport.base import ConnectionClosed
from kohakuterrarium.laboratory._internal.transport.ws import (
    LAB_WS_MAX_SIZE,
    MOST_OF_A_STRANGER,
    SILENCE_SECONDS,
    limit_messages,
)
from kohakuterrarium.utils.timing.clock import awake

_GOODBYE_SECONDS = 2.0
_TRY_LATER = 1013


class LineConnection:
    """One machine that comes in through a tunnel."""

    def __init__(
        self, scope: Scope, receive: Receive, send: Send, *, private: bool
    ) -> None:
        socket = scope.get("extensions", {}).get(SOCKET)
        self._socket = socket() if socket is not None else None
        if self._socket is not None:
            self._socket.is_line = True
            self._bound(MOST_OF_A_STRANGER)
        self._is_trusted = False
        self._receive = receive
        self._send = send
        self._heard_at = awake()
        self._closed = asyncio.Event()
        self.is_private = private

    @property
    def is_alive(self) -> bool:
        return not self._closed.is_set()

    @property
    def heard_at(self) -> float:
        """When something came last, also a part of a message."""
        return self._socket.heard_at if self._socket is not None else self._heard_at

    def trust(self) -> None:
        """The machine proved its pairing: it may send whole sessions."""
        self._is_trusted = True
        if self._socket is not None:
            self._bound(None)

    def _bound(self, most: int | None) -> None:
        self._socket.most = most
        limit_messages(self._socket.conn, most or LAB_WS_MAX_SIZE)

    async def turn_away(self) -> None:
        """Say before it is accepted that there is no room now."""
        self._closed.set()
        await self._send({"type": "websocket.close", "code": _TRY_LATER})

    async def accept(self) -> None:
        await self._send({"type": "websocket.accept"})

    async def send_frame(self, data: bytes) -> None:
        if self._closed.is_set():
            raise ConnectionClosed("line: closed")
        try:
            await self._send({"type": "websocket.send", "bytes": data})
        except (OSError, RuntimeError) as exc:
            self._closed.set()
            raise ConnectionClosed(f"line: {exc}") from exc

    async def recv_frame(self) -> bytes:
        if self._closed.is_set():
            raise ConnectionClosed("line: closed")
        message = await self._next_message()
        if message["type"] != "websocket.receive":
            self._closed.set()
            raise ConnectionClosed("line: the machine left")
        self._heard_at = awake()
        data = message.get("bytes") or (message.get("text") or "").encode("utf-8")
        if not self._is_trusted and len(data) > MOST_OF_A_STRANGER:
            raise ConnectionClosed("line: too long for somebody unknown")
        return data

    async def _next_message(self):
        while True:
            left = self.heard_at + SILENCE_SECONDS - awake()
            try:
                return await asyncio.wait_for(self._receive(), max(left, 1.0))
            except asyncio.TimeoutError:
                if self.heard_at + SILENCE_SECONDS <= awake():
                    raise ConnectionClosed(
                        f"line: nothing heard for {SILENCE_SECONDS:g} s"
                    ) from None

    async def close(self) -> None:
        if self._closed.is_set():
            return
        self._closed.set()
        with suppress(OSError, RuntimeError, asyncio.TimeoutError):
            goodbye = self._send({"type": "websocket.close", "code": 1000})
            await asyncio.wait_for(goodbye, _GOODBYE_SECONDS)

    async def ended(self) -> None:
        """Return once either end has closed the line."""
        await self._closed.wait()


__all__ = ["LineConnection"]
