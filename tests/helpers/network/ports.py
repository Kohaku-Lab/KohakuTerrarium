"""Ports for servers that a test starts, also again after it ended them, and how a test
connects to those."""

import random
import socket
import sys

import httpx

# Each request has a connection of its own: a server ends one that is not used for a few
# seconds, and a request sent on it at that moment gets no answer.
OWN_CONNECTIONS = httpx.Limits(max_keepalive_connections=0)

# Below what Linux, macOS and Windows give to outgoing connections.
_PORTS = range(22_000, 27_000)
# A port is taken by the test process that holds the one this much above it.
_HELD_ABOVE = 5_000
_random = random.SystemRandom()
_held: list[socket.socket] = []
# The phones of the tests: each block is taken by the process that holds one port.
_PHONES_HELD_FROM = 32_000
# On Windows a port is free again at once, so that few do for one process.
_BLOCK = 40 if sys.platform == "win32" else 200
# After each range as many ports are free: a phone also has the one 3000 above its own.
_BLOCKS = [*range(10_000, 13_000, _BLOCK), *range(16_000, 19_000, _BLOCK)]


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


def phone_ports() -> range:
    """The even ports of a block that no other process with tests gets until this ends.

    There are many: on Linux and macOS one rests for a minute after its phone. A phone
    also has the next port, and one 3000 above.
    """
    for number in _random.sample(range(len(_BLOCKS)), len(_BLOCKS)):
        holder = _bound("127.0.0.1", _PHONES_HELD_FROM + number)
        if holder is not None:
            _held.append(holder)
            return range(_BLOCKS[number], _BLOCKS[number] + _BLOCK, 2)
    raise RuntimeError("Too many processes with tests of phones run at the same time")


def _bound(host: str, port: int) -> socket.socket | None:
    one = socket.socket()
    try:
        one.bind((host, port))
    except OSError:
        one.close()
        return None
    return one
