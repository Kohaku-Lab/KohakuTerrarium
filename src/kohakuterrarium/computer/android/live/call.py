"""One call to the emulator whose answer is a stream of messages (gRPC over HTTP/2).

Only what such a call needs is here: one stream, plain text to this computer, and no
reading of headers. ``room`` is how many bytes the other side may send ahead.
"""

import asyncio
import struct
from collections.abc import AsyncIterator
from contextlib import suppress

from kohakuterrarium.utils.network.local_port import open_local

GREETING = b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"
DATA, HEADERS, RESET, SETTINGS, PING, GO_AWAY, ROOM = 0, 1, 3, 4, 6, 7, 8
END_OF_STREAM = ACKNOWLEDGED = 0x1
END_OF_HEADERS, PADDED = 0x4, 0x8
_NO_TABLE, _NO_PUSH, _ROOM_SETTING, _LARGEST_PART = 1, 2, 4, 5
FIRST_ROOM = 65_535
PART_BYTES = 1 << 20
STREAM = 1
HEAD_BYTES, MESSAGE_HEAD_BYTES = 9, 5


class CallError(Exception):
    """The emulator refused the call, ended it, or is gone."""


class Call:
    """Messages of one call, each asked for with ``next``."""

    def __init__(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self._reader, self._writer = reader, writer
        self._parts = self._data()
        self._rest = b""

    @classmethod
    async def start(
        cls, port: int, token: str, path: str, message: bytes, room: int
    ) -> "Call":
        try:
            reader, writer = await open_local(port, limit=PART_BYTES)
        except OSError as exc:
            raise CallError("the emulator does not listen for it") from exc
        settings = {_NO_TABLE: 0, _NO_PUSH: 0}
        settings |= {_ROOM_SETTING: room, _LARGEST_PART: PART_BYTES}
        headers = {
            ":method": "POST",
            ":scheme": "http",
            ":path": path,
            ":authority": f"127.0.0.1:{port}",
            "te": "trailers",
            "content-type": "application/grpc",
            "authorization": f"Bearer {token}",
        }
        call = cls(reader, writer)
        writer.write(GREETING)
        call._send(
            SETTINGS, 0, 0, b"".join(struct.pack(">HI", *s) for s in settings.items())
        )
        if room > FIRST_ROOM:
            call._send(ROOM, 0, 0, struct.pack(">I", room - FIRST_ROOM))
        packed = b"".join(
            b"\0" + _text(name) + _text(value) for name, value in headers.items()
        )
        call._send(HEADERS, END_OF_HEADERS, STREAM, packed)
        body = struct.pack(">BI", 0, len(message)) + message
        call._send(DATA, END_OF_STREAM, STREAM, body)
        return call

    async def next(self) -> bytearray:
        """The next message. Before this is asked, no more than ``room`` is sent."""
        try:
            _, length = struct.unpack(">BI", await self._take(MESSAGE_HEAD_BYTES))
            return await self._take(length)
        except (OSError, asyncio.IncompleteReadError, StopAsyncIteration) as exc:
            raise CallError("the emulator ended the call") from exc

    async def close(self) -> None:
        self._writer.close()
        with suppress(OSError):
            await self._writer.wait_closed()

    async def _take(self, length: int) -> bytearray:
        taken = bytearray(self._rest[:length])
        self._rest = self._rest[length:]
        while len(taken) < length:
            part = await anext(self._parts)
            missing = length - len(taken)
            taken += part[:missing]
            self._rest = part[missing:]
        return taken

    async def _data(self) -> AsyncIterator[bytes]:
        """What the stream carries; everything else on the line is dealt with here."""
        while True:
            head = await self._reader.readexactly(HEAD_BYTES)
            length = int.from_bytes(head[:3], "big")
            kind, flags = head[3], head[4]
            body = await self._reader.readexactly(length)
            if kind == DATA:
                if flags & PADDED:
                    yield body[1 : length - body[0]]
                else:
                    yield body
                if length:
                    # taken, so that much more may come
                    for stream in (0, STREAM):
                        self._send(ROOM, 0, stream, struct.pack(">I", length))
            elif kind in (SETTINGS, PING) and not flags & ACKNOWLEDGED:
                answer = body if kind == PING else b""
                self._send(kind, ACKNOWLEDGED, 0, answer)
            if kind in (RESET, GO_AWAY):
                return
            if kind in (DATA, HEADERS) and flags & END_OF_STREAM:
                return

    def _send(self, kind: int, flags: int, stream: int, body: bytes) -> None:
        head = len(body).to_bytes(3, "big") + bytes((kind, flags))
        self._writer.write(head + struct.pack(">I", stream) + body)


def _text(text: str) -> bytes:
    """A text of a header: its length in the short form of HTTP/2, then itself."""
    raw = text.encode("ascii")
    length = len(raw)
    if length < 0x7F:
        return bytes((length,)) + raw
    head, length = bytearray((0x7F,)), length - 0x7F
    while length >= 0x80:
        head.append(length & 0x7F | 0x80)
        length >>= 7
    head.append(length)
    return bytes(head) + raw
