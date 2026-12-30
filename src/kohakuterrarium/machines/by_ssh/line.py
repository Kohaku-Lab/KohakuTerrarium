"""The connection of the laboratory that comes over the line to a server."""

import asyncio
from collections.abc import Callable

from kohakuterrarium.hypha.errors import ThereError
from kohakuterrarium.hypha.link import LinkStream
from kohakuterrarium.laboratory._internal.transport.framed import FramedConnection
from kohakuterrarium.machines.by_ssh.flow import Flow


class ServerLine(FramedConnection):
    """What the door for paired machines takes for one that came to it.

    ``is_in`` is called once the machine proved who it is and was let in.
    """

    def __init__(self, stream: LinkStream, is_in: Callable[[], None]) -> None:
        super().__init__(self, "ssh")
        self._stream, self._is_in = stream, is_in
        self._flow = Flow(stream.send, stream.receive)
        self._running = asyncio.create_task(self._run())

    async def _run(self) -> None:
        try:
            await self._flow.run()
        except (EOFError, OSError, ThereError):
            # Reading tells the end; the line itself says why.
            return

    # As the pipe of the frames

    async def read(self) -> bytes:
        return await self._flow.read()

    async def write(self, data: bytes) -> None:
        await self._flow.write(data)

    # As a connection

    async def close(self) -> None:
        if not self._running.done():
            await self._stream.close()
            self._running.cancel()
        self._closed.set()

    def trust(self) -> None:
        super().trust()
        self._is_in()

    async def accept(self) -> None:
        """It is here already."""

    async def turn_away(self) -> None:
        await self.close()


__all__ = ["ServerLine"]
