"""The network of a phone in a lift, between a page and its server."""

import asyncio
import threading
from contextlib import suppress

from tests.helpers.waiting import wait_until_sync


class Lift:
    """A way to a local port. ``leave_network`` ends it without a word to either side:
    the connections stay open and carry nothing, also after ``come_back``; new ones wait.
    """

    def __init__(self, target: int) -> None:
        self._target = target
        self._loop = asyncio.new_event_loop()
        self._passes = asyncio.Event()
        self._passes.set()
        self._open: list[asyncio.Event] = []
        self._ways: set[asyncio.Task] = set()
        self.port = 0

    def __enter__(self) -> "Lift":
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        wait_until_sync(lambda: self.port, what="the lift")
        return self

    def __exit__(self, *_exc) -> None:
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(10)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def leave_network(self) -> None:
        self._loop.call_soon_threadsafe(self._leave)

    def come_back(self) -> None:
        self._loop.call_soon_threadsafe(self._passes.set)

    def _leave(self) -> None:
        self._passes.clear()
        for dead in self._open:
            dead.set()
        self._open.clear()

    def _run(self) -> None:
        server = self._loop.run_until_complete(
            asyncio.start_server(self._serve, "127.0.0.1", 0)
        )
        self.port = server.sockets[0].getsockname()[1]
        self._loop.run_forever()
        server.close()
        for way in list(self._ways):
            way.cancel()
        self._loop.run_until_complete(
            asyncio.gather(*self._ways, return_exceptions=True)
        )
        self._loop.close()

    async def _serve(self, reader, writer) -> None:
        self._ways.add(asyncio.current_task())
        await self._passes.wait()
        dead = asyncio.Event()
        self._open.append(dead)
        with suppress(OSError):
            back, there = await asyncio.open_connection("127.0.0.1", self._target)
            await asyncio.gather(
                self._carry(reader, there, dead), self._carry(back, writer, dead)
            )
        writer.close()
        self._ways.discard(asyncio.current_task())

    async def _carry(self, reader, writer, dead: asyncio.Event) -> None:
        with suppress(OSError):
            while data := await reader.read(65536):
                if dead.is_set():
                    # Neither side hears of it.
                    await asyncio.Event().wait()
                writer.write(data)
                await writer.drain()
        if not dead.is_set():
            writer.close()
