"""Unit tests for :mod:`kohakuterrarium.llm.endpoint`."""

import asyncio
import socket

import pytest

from kohakuterrarium.llm.endpoint import listens


class _PlainLoop(asyncio.SelectorEventLoop):
    """A loop that connects as uvloop does: to one address, without a race of several."""

    async def create_connection(self, protocol_factory, host=None, port=None):
        return await super().create_connection(protocol_factory, host, port)

    async def getaddrinfo(self, host, port, **_kwargs):
        if host != "model.test":
            return await super().getaddrinfo(host, port, type=socket.SOCK_STREAM)
        kind = (socket.AF_INET, socket.SOCK_STREAM, 0, "")
        return [(*kind, (one, port)) for one in ("127.0.0.2", "127.0.0.1")]


@pytest.mark.parametrize("name", ["127.0.0.1", "model.test"])
def test_a_server_is_found_at_any_address_of_its_name(name):
    async def story() -> list[bool]:
        server = await asyncio.start_server(
            lambda _reader, writer: writer.close(), "127.0.0.1", 0
        )
        port = server.sockets[0].getsockname()[1]
        found = [await listens(f"http://{name}:{port}/v1")]
        server.close()
        await server.wait_closed()
        return [*found, await listens(f"http://{name}:{port}/v1")]

    with asyncio.Runner(loop_factory=_PlainLoop) as runner:
        assert runner.run(story()) == [True, False]
