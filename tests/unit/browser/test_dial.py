"""Unit tests for kohakuterrarium.browser.dial."""

import asyncio
import errno
import socket

import pytest

from kohakuterrarium.browser.dial import failure_reason, lacks_local_port


async def test_a_local_port_still_tied_to_the_same_server_is_recognised():
    with socket.socket() as server, socket.socket() as first, socket.socket() as again:
        server.bind(("127.0.0.1", 0))
        server.listen()
        for client in (first, again):
            client.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        first.bind(("127.0.0.1", 0))
        first.connect(server.getsockname())
        again.setblocking(False)
        with pytest.raises(OSError) as caught:
            again.bind(first.getsockname())
            await asyncio.get_running_loop().sock_connect(again, server.getsockname())
    assert lacks_local_port(caught.value), caught.value
    assert failure_reason(caught.value) == "this computer had no free network port"


@pytest.mark.parametrize("name", ["EADDRINUSE", "EADDRNOTAVAIL", "ENOBUFS"])
def test_errors_that_mean_no_local_port(name):
    assert lacks_local_port(OSError(getattr(errno, name), "x"))


async def test_a_refused_connection_is_the_other_side():
    with socket.socket() as closed:
        closed.bind(("127.0.0.1", 0))
        address = closed.getsockname()
    with pytest.raises(OSError) as caught:
        await asyncio.open_connection(*address)
    assert not lacks_local_port(caught.value)
    assert failure_reason(caught.value) == "the connection was refused"


def test_other_reasons():
    assert failure_reason(asyncio.TimeoutError()) == "no answer in time"
    assert failure_reason(OSError("odd")) == ""
    assert not lacks_local_port(asyncio.TimeoutError())
