"""Connections to programs of this computer."""

import asyncio

from kohakuterrarium.utils.network.local_port import open_local
from tests.helpers.system.other_process import run_elsewhere

# In a process of its own: the tests here refuse closed ports by themselves.
CLOSED = """
import asyncio, socket
from kohakuterrarium.utils.network.local_port import open_local

with socket.socket() as taken:
    taken.bind(("127.0.0.1", 0))
    port = taken.getsockname()[1]


async def ask():
    try:
        await asyncio.wait_for(open_local(port), 1.5)
    except Exception as error:
        return type(error).__name__


print(asyncio.run(ask()))
"""


def test_a_closed_port_is_refused_before_windows_asks_again():
    assert run_elsewhere(CLOSED) == "ConnectionRefusedError"


async def test_an_open_port_answers_with_the_given_limit():
    async def greet(reader, writer):
        writer.write(await reader.readline())
        writer.close()

    server = await asyncio.start_server(greet, "127.0.0.1", 0, limit=1 << 20)
    async with server:
        port = server.sockets[0].getsockname()[1]
        reader, writer = await open_local(port, limit=1 << 20)
        writer.write(b"x" * 200_000 + b"\n")
        assert len(await reader.readline()) == 200_001
        writer.close()
