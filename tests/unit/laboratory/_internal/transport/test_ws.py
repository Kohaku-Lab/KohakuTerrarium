"""Unit tests for :mod:`kohakuterrarium.laboratory._internal.transport.ws`."""

import asyncio

import pytest

from kohakuterrarium.laboratory._internal.transport.base import (
    ConnectionClosed,
    ConnectionRefused,
)
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport


@pytest.mark.parametrize(
    ("address", "reason"),
    [("nohostport", "invalid bind addr"), ("127.0.0.1:x", "invalid port")],
)
async def test_an_address_without_a_port_is_refused_by_name(address, reason):
    with pytest.raises(ValueError, match=reason):
        await WebSocketTransport().serve(address)


@pytest.mark.parametrize("url", ["ws://127.0.0.1:1", "not-a-url://garbage"])
async def test_where_nobody_listens_the_connection_is_refused(url):
    with pytest.raises(ConnectionRefused):
        await WebSocketTransport().connect(url)


async def test_frames_go_both_ways_until_one_end_closes():
    transport = WebSocketTransport()
    server = await transport.serve("127.0.0.1:0/_lab")

    async def answer():
        connection = await anext(aiter(server.connections()))
        await connection.send_frame(b"server:" + await connection.recv_frame())

    answering = asyncio.create_task(answer())
    try:
        host, port = server.local_addr
        client = await transport.connect(f"ws://{host}:{port}")
        await client.send_frame(b"hi")
        assert await asyncio.wait_for(client.recv_frame(), 30) == b"server:hi"
        assert client.is_alive
        await client.close()
        for use in (client.recv_frame, lambda: client.send_frame(b"x")):
            with pytest.raises(ConnectionClosed):
                await use()
    finally:
        answering.cancel()
        await asyncio.gather(answering, return_exceptions=True)
        await server.close()
