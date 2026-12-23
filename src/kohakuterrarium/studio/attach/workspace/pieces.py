"""Send files to and from another machine in pieces, several on the way at once."""

import asyncio
import time
from collections import deque
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable
from typing import Any

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.laboratory.delivery.pace import Pace
from kohakuterrarium.terrarium.service.node.stream import NodeStream

# ``ask(offset, size)`` reads one piece of a file.
Ask = Callable[[int, int], Awaitable[dict[str, Any]]]

# Pieces of one file that are on the way or wait for the reader.
PIECES_AHEAD = 4


async def pieces_in_order(
    ask: Ask, start: int, end: int, pace: Pace
) -> AsyncGenerator[dict[str, Any], None]:
    """The pieces from ``start`` to ``end``, never far ahead of who takes them."""
    room = asyncio.Semaphore(PIECES_AHEAD)
    asked: asyncio.Queue[asyncio.Task] = asyncio.Queue()

    async def ask_ahead() -> None:
        offset = start
        while offset < end:
            await room.acquire()
            most = await pace.take()
            size = min(most, end - offset)
            pace.give_back(most - size)
            asked.put_nowait(_paced(ask, offset, size, pace))
            offset += size

    asking = asyncio.create_task(ask_ahead())
    try:
        offset = start
        while offset < end:
            piece = await (await asked.get())
            if not piece["data"]:
                return
            yield piece
            offset += len(piece["data"])
            room.release()
    finally:
        asking.cancel()
        left = [asking]
        while not asked.empty():
            left.append(asked.get_nowait())
            left[-1].cancel()
        await asyncio.gather(*left, return_exceptions=True)


def _paced(ask: Ask, offset: int, size: int, pace: Pace) -> asyncio.Task:
    began = time.monotonic()
    task = asyncio.ensure_future(ask(offset, size))
    task.add_done_callback(lambda _task: pace.done(size, began))
    return task


async def send_in_pieces(
    stream: NodeStream, chunks: AsyncIterator[bytes], pace: Pace, where: str
) -> dict[str, Any]:
    """Send the bytes to an upload stream as they arrive; returns its last answer.

    They are never far ahead of the disk there, and nothing more is sent once the
    other side has ended.
    """
    on_the_way: deque[tuple[int, float]] = deque()

    async def send() -> None:
        async for piece in _cut(chunks, pace):
            await pace.take(len(piece))
            on_the_way.append((len(piece), time.monotonic()))
            await stream.send({"data": piece})
        await stream.send({"end": True})

    async def answers() -> dict[str, Any]:
        async for frame in stream:
            if "size" in frame:
                return frame
            pace.done(*on_the_way.popleft())
        raise WorkspaceFileError("failed", f"{where} did not finish the upload")

    sending = asyncio.create_task(send())
    reading = asyncio.create_task(answers())
    try:
        await asyncio.wait({sending, reading}, return_when=asyncio.FIRST_COMPLETED)
        if not reading.done():
            await sending
        return await reading
    finally:
        sending.cancel()
        reading.cancel()
        await asyncio.gather(sending, reading, return_exceptions=True)
        for size, _ in on_the_way:
            pace.give_back(size)


async def _cut(chunks: AsyncIterator[bytes], pace: Pace) -> AsyncIterator[bytes]:
    """The same bytes in pieces of the size that fits the line now."""
    waiting = bytearray()
    async for chunk in chunks:
        waiting += chunk
        while len(waiting) >= (size := pace.piece):
            yield bytes(waiting[:size])
            del waiting[:size]
    if waiting:
        yield bytes(waiting)


__all__ = ["Ask", "PIECES_AHEAD", "pieces_in_order", "send_in_pieces"]
