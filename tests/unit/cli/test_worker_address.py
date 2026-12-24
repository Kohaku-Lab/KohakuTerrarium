"""A worker on the computer of its host is told where that listens."""

import socket
from contextlib import ExitStack

import pytest

from kohakuterrarium.cli.worker_address import address_meant

HERE, NETWORK = "127.0.0.1", "::1"


def _listen(host: str, port: int = 0) -> socket.socket:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    return socket.create_server((host, port), family=family)


@pytest.mark.parametrize(
    ("url", "at", "meant"),
    [
        ("ws://127.0.0.1:{port}", [NETWORK], "ws://[::1]:{port}"),
        ("ws://localhost:{port}", [NETWORK], "ws://[::1]:{port}"),
        ("ws://127.0.0.1:{port}", [NETWORK, HERE], ""),
        ("ws://127.0.0.1:{port}", [], ""),
        ("ws://192.0.2.7:{port}", [NETWORK], ""),
    ],
)
def test_the_address_meant(url, at, meant):
    with _listen(NETWORK) as free:
        port = free.getsockname()[1]
    with ExitStack() as open_:
        for host in at:
            open_.enter_context(_listen(host, port))
        found = address_meant(url.format(port=port), lambda: NETWORK)
    assert found == meant.format(port=port)
