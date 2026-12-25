"""Two-way frame streams between a caller and a handler that runs on a node.

The handler holds a :class:`NodePort`, the caller a :class:`NodeStream`. Frames are
plain dicts. A stream ends when the handler returns, fails or is cancelled by the
caller; a failure is raised where the caller reads.
"""

import asyncio
import math
from collections.abc import Awaitable, Callable
from typing import Any

from kohakuterrarium.terrarium.service.node.link import NodeFailedError, NodeLostError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# A handler that awaits ``send`` waits while this many frames are unsent.
SEND_BACKLOG = 4096
# How long a handler may take for the frames a caller sent just before it left.
LEAVE_SECONDS = 5.0
# The frame of a caller that says it is done with one of the handler's.
_TAKEN = {"node_stream": "taken"}


class NodePort:
    """The handler's end of a stream."""

    def __init__(self) -> None:
        self.closed = False
        self._takes_input = True
        self._out: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
        self._in: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._ready: asyncio.Future = asyncio.get_running_loop().create_future()
        self._room = asyncio.Event()
        self._room.set()
        # How many frames may be on the way, and how many are.
        self._window = math.inf
        self._on_the_way = 0
        # Set while no frame of the caller waits for the handler.
        self._idle = asyncio.Event()
        self._idle.set()

    def ready(
        self,
        setup: dict[str, Any] | None = None,
        *,
        takes_input: bool = True,
        window: int | None = None,
    ) -> None:
        """Let the caller go on; an error before this is raised by ``node_stream``.

        Without ``takes_input`` the frames of the caller are dropped. With ``window``,
        ``send`` waits while so many frames were sent and not :meth:`NodeStream.taken`.
        """
        self._takes_input = takes_input
        if window is not None:
            self._window = window
        if not self._ready.done():
            self._ready.set_result(setup or {})

    def put_nowait(self, frame: dict[str, Any]) -> None:
        if not self.closed:
            self._out.put_nowait(frame)

    async def send(self, frame: dict[str, Any]) -> None:
        """Queue ``frame``, waiting while the caller is far behind."""
        while not self.closed and (
            self._out.qsize() >= SEND_BACKLOG or self._on_the_way >= self._window
        ):
            self._room.clear()
            await self._room.wait()
        self._on_the_way += 1
        self.put_nowait(frame)

    async def receive(self) -> dict[str, Any]:
        """The caller's next frame; those it sent before it left all arrive."""
        if self._in.empty():
            self._idle.set()
        return await self._in.get()

    def end(self) -> None:
        """Mark the end of the handler's frames."""
        self._out.put_nowait(None)

    def put(self, frame: dict[str, Any]) -> None:
        """Hand over a frame of the caller."""
        if frame == _TAKEN:
            self._on_the_way -= 1
            self._room.set()
            return
        if not self._takes_input:
            return
        self._idle.clear()
        self._in.put_nowait(frame)

    async def take(self) -> dict[str, Any] | None:
        """The next frame for the caller, ``None`` after the last."""
        frame = await self._out.get()
        self._room.set()
        return frame

    def take_waiting(self, limit: int) -> list[dict[str, Any]]:
        """Up to ``limit`` queued frames, never the mark of the end."""
        found: list[dict[str, Any]] = []
        while len(found) < limit and not self._out.empty():
            frame = self._out.get_nowait()
            if frame is None:
                self._out.put_nowait(None)
                break
            found.append(frame)
        return found


class PortRun:
    """A handler at work on its port."""

    def __init__(
        self,
        handler: Callable[..., Awaitable[None]],
        service: Any,
        args: dict[str, Any],
    ) -> None:
        self.port = NodePort()
        self._ended = False
        self.task = asyncio.create_task(handler(service, self.port, **args))
        self.task.add_done_callback(lambda _task: self.port.end())

    async def setup(self) -> dict[str, Any]:
        """What the handler says once it is ready; raises when it fails before."""
        ready = self.port._ready
        await asyncio.wait({ready, self.task}, return_when=asyncio.FIRST_COMPLETED)
        if ready.done():
            return ready.result()
        ready.cancel()
        if self.task.cancelled():
            raise NodeFailedError("the stream was stopped before it began")
        error = self.task.exception()
        if error is not None:
            raise error
        return {}

    async def next(self) -> dict[str, Any] | None:
        """The next frame, ``None`` after the last; raises the handler's failure."""
        if self._ended:
            return None
        frame = await self.port.take()
        if frame is not None:
            return frame
        self._ended = True
        if not self.task.cancelled() and (error := self.task.exception()) is not None:
            raise error
        return None

    def waiting(self, limit: int) -> list[dict[str, Any]]:
        """Up to ``limit`` further frames that are already there."""
        return self.port.take_waiting(limit)

    def _leave(self) -> None:
        self.port.closed = True
        self.port._room.set()

    def abort(self) -> None:
        """End the handler at once."""
        self._leave()
        self.task.cancel()

    async def stop(self) -> None:
        """End the handler once it has taken the frames the caller sent."""
        self._leave()
        try:
            if not self.task.done():
                await asyncio.wait_for(self.port._idle.wait(), LEAVE_SECONDS)
        except asyncio.TimeoutError:
            logger.warning("a stream handler left frames of its caller unread")
        finally:
            self.task.cancel()
        await asyncio.wait({self.task})


class NodeStream:
    """The caller's end of a stream; leave it with ``async with`` or :meth:`aclose`."""

    setup: dict[str, Any]
    # The machine of the handler; empty when it is this one.
    node = ""

    def patience(self) -> float:
        """Seconds until the handler's machine counts as silent; 0 or less: it is."""
        return math.inf

    def __aiter__(self) -> "NodeStream":
        return self

    async def __anext__(self) -> dict[str, Any]:
        raise NotImplementedError

    def waiting(self, limit: int) -> list[dict[str, Any]]:
        """Up to ``limit`` further frames that are already here."""
        return []

    async def send(self, frame: dict[str, Any]) -> None:
        raise NotImplementedError

    async def taken(self) -> None:
        """Say that one more frame is done with, to a handler that has a window."""
        try:
            await self.send(_TAKEN)
        except NodeLostError:
            # The next frame that is asked for tells it.
            pass

    async def aclose(self) -> None:
        raise NotImplementedError

    async def __aenter__(self) -> "NodeStream":
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()


class LocalNodeStream(NodeStream):
    """A stream whose handler runs in this process, on the same event loop."""

    def __init__(self, run: PortRun, setup: dict[str, Any]) -> None:
        self.setup = setup
        self._run = run

    @classmethod
    async def open(
        cls, handler: Callable[..., Awaitable[None]], service: Any, args: dict[str, Any]
    ) -> "LocalNodeStream":
        run = PortRun(handler, service, args)
        try:
            return cls(run, await run.setup())
        except BaseException:
            await run.stop()
            raise

    async def __anext__(self) -> dict[str, Any]:
        frame = await self._run.next()
        if frame is None:
            raise StopAsyncIteration
        return frame

    def waiting(self, limit: int) -> list[dict[str, Any]]:
        return self._run.waiting(limit)

    async def send(self, frame: dict[str, Any]) -> None:
        self._run.port.put(frame)

    async def aclose(self) -> None:
        await self._run.stop()


__all__ = ["LocalNodeStream", "NodePort", "NodeStream", "PortRun"]
