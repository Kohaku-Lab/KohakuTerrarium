"""Unit tests for :mod:`kohakuterrarium.laboratory._internal.transport.inproc`."""

import asyncio

import pytest

from kohakuterrarium.laboratory._internal.transport.base import (
    AddressInUse,
    ConnectionClosed,
    ConnectionRefused,
)
from kohakuterrarium.laboratory._internal.transport.inproc import InProcTransport

ADDRESS = "somewhere"


@pytest.fixture
async def server():
    InProcTransport._clear_registry()
    server = await InProcTransport().serve(ADDRESS)
    yield server
    await server.close()
    InProcTransport._clear_registry()


async def test_an_address_belongs_to_its_server_until_that_closes(server):
    transport = InProcTransport()
    with pytest.raises(AddressInUse):
        await transport.serve(ADDRESS)
    with pytest.raises(ConnectionRefused):
        await transport.connect("elsewhere")

    async def accepted():
        return [one async for one in server.connections()]

    accepting = asyncio.create_task(accepted())
    await asyncio.sleep(0)
    await server.close()
    await server.close()
    assert await asyncio.wait_for(accepting, 10) == []
    with pytest.raises(ConnectionRefused):
        await transport.connect(ADDRESS)


@pytest.mark.parametrize("who", ["this end", "the other end"])
async def test_a_closed_line_says_so_to_both_ends(server, who):
    near = await InProcTransport().connect(ADDRESS)
    far = await anext(aiter(server.connections()))
    reading = asyncio.create_task(near.recv_frame())
    await asyncio.sleep(0)
    await (near if who == "this end" else far).close()
    with pytest.raises(ConnectionClosed):
        await asyncio.wait_for(reading, 30)
    assert not near.is_alive
    with pytest.raises(ConnectionClosed):
        await near.send_frame(b"x")
