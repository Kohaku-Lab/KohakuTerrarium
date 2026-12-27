"""Two-way streams, and the one that carries a connection made here."""

import asyncio
import socket
from typing import Any

PIECE = 64 * 1024


class Port:
    """This end of a stream; frames are plain dicts, with bytes behind them if need be."""

    def __init__(self, number: int, out: Any) -> None:
        self._number, self._out = number, out
        self._in: asyncio.Queue[tuple[dict[str, Any], bytes]] = asyncio.Queue()

    def tell(self, frame: dict[str, Any], body: bytes = b"") -> None:
        """Send a frame without waiting for room."""
        self._out.put({"from": self._number, "frame": frame}, body)

    async def send(self, frame: dict[str, Any], body: bytes = b"") -> None:
        """Send a frame, waiting while the line is full."""
        self.tell(frame, body)
        await self._out.room()

    def take(self, frame: dict[str, Any], body: bytes) -> None:
        """A frame of KT has come."""
        self._in.put_nowait((frame, body))

    async def receive(self) -> dict[str, Any]:
        """The next frame of KT."""
        return (await self._in.get())[0]

    async def receive_bytes(self) -> tuple[dict[str, Any], bytes]:
        """The next frame of KT with its bytes."""
        return await self._in.get()


async def addresses(host: str, port: int) -> list[str]:
    """What ``host`` is called here."""
    found = await asyncio.get_running_loop().getaddrinfo(
        host, port, type=socket.SOCK_STREAM
    )
    return list(dict.fromkeys(str(one[4][0]) for one in found))


async def connect(port: Port, host: str, number: int) -> None:
    """Carry the bytes of a connection to ``host`` from here."""
    reader, writer = await asyncio.open_connection(host, number)
    await port.send({"ready": True})

    async def outward() -> None:
        while True:
            head, body = await port.receive_bytes()
            if head.get("eof"):
                if writer.can_write_eof():
                    writer.write_eof()
                return
            writer.write(body)
            await writer.drain()

    sending = asyncio.create_task(outward())
    try:
        while data := await reader.read(PIECE):
            await port.send({"data": True}, data)
        await port.send({"eof": True})
    finally:
        sending.cancel()
        writer.close()


__all__ = ["Port", "addresses", "connect"]
