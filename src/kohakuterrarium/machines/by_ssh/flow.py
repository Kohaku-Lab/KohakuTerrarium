"""Bytes both ways over a stream of ``hypha``, neither side ahead of the other.

Both ends use it, so this module needs the standard library alone.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

# So much may be on its way to an end that has not taken it.
WINDOW = 8 * 1024 * 1024
PIECE = 256 * 1024

Frame = tuple[dict[str, Any], bytes]


class Flow:
    """One end; :meth:`run` takes in what comes and has to run all the time."""

    def __init__(
        self,
        send: Callable[[dict[str, Any], bytes], Awaitable[None]],
        receive: Callable[[], Awaitable[Frame]],
    ) -> None:
        self._send, self._receive = send, receive
        self._here: asyncio.Queue[bytes] = asyncio.Queue()
        self._sent = 0
        self._room = asyncio.Event()
        self._over = False

    async def run(self) -> None:
        """Take frames until the other end is through or the line is gone."""
        try:
            while True:
                head, body = await self._receive()
                if took := head.get("took"):
                    self._sent -= took
                    self._room.set()
                elif head.get("end"):
                    return
                elif body:
                    self._here.put_nowait(body)
        finally:
            self._over = True
            self._here.put_nowait(b"")
            self._room.set()

    async def read(self) -> bytes:
        """What came next; empty at the end."""
        data = await self._here.get()
        if not data:
            self._here.put_nowait(b"")
        elif not self._over:
            await self._send({"took": len(data)}, b"")
        return data

    async def write(self, data: bytes) -> None:
        """Send ``data`` as the other end takes it; ``ConnectionError`` when it is gone."""
        view = memoryview(data)
        for at in range(0, len(view), PIECE):
            while self._sent >= WINDOW and not self._over:
                self._room.clear()
                await self._room.wait()
            if self._over:
                raise ConnectionResetError("the other end is gone")
            piece = bytes(view[at : at + PIECE])
            self._sent += len(piece)
            await self._send({"data": True}, piece)

    async def end(self) -> None:
        """Tell the other end that nothing more comes."""
        if not self._over:
            await self._send({"end": True}, b"")


__all__ = ["PIECE", "WINDOW", "Flow"]
