"""The laboratory's bytes inside the line to a server: whole, in order, never far ahead."""

import asyncio
import struct

import pytest

from kohakuterrarium.laboratory._internal.transport.base import ConnectionClosed
from kohakuterrarium.laboratory._internal.transport.framed import FramedConnection
from kohakuterrarium.laboratory._internal.transport.ws import MOST_OF_A_STRANGER
from kohakuterrarium.machines.by_ssh.flow import PIECE, WINDOW, Flow

pytestmark = pytest.mark.timeout(30)


def _pair() -> tuple[Flow, Flow, list[int]]:
    """Two ends, and what is under way to the second one, whenever something was sent."""
    ways = asyncio.Queue(), asyncio.Queue()
    under_way = [0]

    def end(out: asyncio.Queue, into: asyncio.Queue) -> Flow:
        async def send(head: dict, body: bytes) -> None:
            if out is ways[0]:
                under_way.append(under_way[-1] + len(body))
            else:
                under_way.append(under_way[-1] - head.get("took", 0))
            await out.put((head, body))

        return Flow(send, into.get)

    return end(*ways), end(ways[1], ways[0]), under_way


async def test_a_large_message_comes_whole_and_never_far_ahead():
    near, far, under_way = _pair()
    running = [asyncio.create_task(one.run()) for one in (near, far)]
    data = bytes(range(256)) * (3 * WINDOW // 256)
    writing = asyncio.create_task(near.write(data))
    came = bytearray()
    while len(came) < len(data):
        came += await far.read()
    await writing
    assert came == data
    assert max(under_way) <= WINDOW + PIECE
    await near.end()
    assert await far.read() == b""
    for one in running:
        one.cancel()


async def test_a_writer_that_waits_hears_that_the_other_end_is_gone():
    near, far, _ = _pair()
    running = asyncio.create_task(near.run())
    writing = asyncio.create_task(near.write(bytes(2 * WINDOW)))
    await asyncio.sleep(0)
    await far.end()
    with pytest.raises(ConnectionError):
        await writing
    await running


class _Pipe:
    def __init__(self, data: bytes) -> None:
        self._data = [data, b""]

    async def read(self) -> bytes:
        return self._data.pop(0)

    async def write(self, data: bytes) -> None: ...

    async def close(self) -> None: ...


async def test_who_is_not_known_yet_cannot_fill_the_memory():
    size = MOST_OF_A_STRANGER + 1
    frame = struct.pack(">I", size) + bytes(size)
    with pytest.raises(ConnectionClosed):
        await FramedConnection(_Pipe(frame)).recv_frame()
    known = FramedConnection(_Pipe(frame))
    known.trust()
    assert len(await known.recv_frame()) == size
