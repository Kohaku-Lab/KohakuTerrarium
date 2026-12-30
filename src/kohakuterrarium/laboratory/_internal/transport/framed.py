"""Frames of the laboratory over a line of plain bytes: each behind its length."""

import asyncio
import struct
from typing import Protocol

from kohakuterrarium.laboratory._internal.transport.base import ConnectionClosed
from kohakuterrarium.laboratory._internal.transport.ws import (
    LAB_WS_MAX_SIZE,
    MOST_OF_A_STRANGER,
)
from kohakuterrarium.utils.timing.clock import awake

_LENGTH = struct.Struct(">I")


class Pipe(Protocol):
    """Bytes both ways, in order."""

    async def read(self) -> bytes:
        """What came next, in pieces of any size; empty at the end."""
        ...

    async def write(self, data: bytes) -> None:
        """Send ``data``, waiting for room; raises ``OSError`` when the line is gone."""
        ...

    async def close(self) -> None: ...


class FramedConnection:
    """A connection of the laboratory over a :class:`Pipe` that nobody else can read."""

    is_private = True

    def __init__(self, pipe: Pipe, name: str = "line", *, trusted: bool = False):
        self._pipe, self._name = pipe, name
        self._most = LAB_WS_MAX_SIZE if trusted else MOST_OF_A_STRANGER
        self._came = bytearray()
        self._heard_at = awake()
        self._writing = asyncio.Lock()
        self._closed = asyncio.Event()

    @property
    def is_alive(self) -> bool:
        return not self._closed.is_set()

    @property
    def heard_at(self) -> float:
        """When bytes came last, also those of a part."""
        return self._heard_at

    def trust(self) -> None:
        self._most = LAB_WS_MAX_SIZE

    async def send_frame(self, data: bytes) -> None:
        if self._closed.is_set():
            raise ConnectionClosed(f"{self._name}: closed")
        try:
            async with self._writing:
                await self._pipe.write(_LENGTH.pack(len(data)) + data)
        except OSError as exc:
            self._closed.set()
            raise ConnectionClosed(f"{self._name}: {exc}") from exc

    async def recv_frame(self) -> bytes:
        if self._closed.is_set():
            raise ConnectionClosed(f"{self._name}: closed")
        await self._until(_LENGTH.size)
        size = _LENGTH.unpack_from(self._came)[0]
        if size > self._most:
            raise ConnectionClosed(f"{self._name}: a frame of {size} bytes is too long")
        end = _LENGTH.size + size
        await self._until(end)
        data = bytes(memoryview(self._came)[_LENGTH.size : end])
        del self._came[:end]
        return data

    async def _until(self, size: int) -> None:
        """Have so many bytes here; what is here stays when this is cancelled."""
        while len(self._came) < size:
            try:
                data = await self._pipe.read()
            except OSError as exc:
                self._closed.set()
                raise ConnectionClosed(f"{self._name}: {exc}") from exc
            if not data:
                self._closed.set()
                raise ConnectionClosed(f"{self._name}: the other end closed it")
            self._heard_at = awake()
            self._came += data

    async def close(self) -> None:
        self._closed.set()
        await self._pipe.close()

    async def ended(self) -> None:
        """Return once either end has closed the line."""
        await self._closed.wait()


__all__ = ["FramedConnection", "Pipe"]
