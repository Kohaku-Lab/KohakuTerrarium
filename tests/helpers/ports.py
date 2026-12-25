"""Ports for servers that a test starts, also again after it ended them."""

import random
import socket

# Below what Linux, macOS and Windows give to outgoing connections.
_PORTS = range(20_000, 26_000)
# A port is taken by the test process that holds the one this much above it.
_HELD_ABOVE = 6_000
_random = random.SystemRandom()
_held: list[socket.socket] = []


def free_port(host: str = "127.0.0.1") -> int:
    """A port of ``host`` that no other test gets, also while its server is away."""
    return free_ports(1, host)[0]


def free_ports(count: int, host: str = "127.0.0.1") -> tuple[int, ...]:
    """Different ports of ``host`` that nobody uses, kept until this process ends."""
    found: list[int] = []
    while len(found) < count:
        port = _random.choice(_PORTS)
        if (holder := _bound("127.0.0.1", port + _HELD_ABOVE)) is None:
            continue
        _held.append(holder)
        if (probe := _bound(host, port)) is not None:
            probe.close()
            found.append(port)
    return tuple(found)


def _bound(host: str, port: int) -> socket.socket | None:
    one = socket.socket()
    try:
        one.bind((host, port))
    except OSError:
        one.close()
        return None
    return one
