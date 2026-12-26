"""Ports for servers that a test starts, also again after it ended them."""

import random
import socket
import sys

# Below what Linux, macOS and Windows give to outgoing connections.
_PORTS = range(20_000, 26_000)
# A port is taken by the test process that holds the one this much above it.
_HELD_ABOVE = 6_000
_random = random.SystemRandom()
_held: list[socket.socket] = []
# The phones of the tests: each block is taken by the process that holds one port.
_PHONES_FROM, _PHONES_HELD_FROM = 10_000, 19_000
# On Windows a port is free again at once, so that few do for one process.
_BLOCK = 40 if sys.platform == "win32" else 200
_BLOCKS = 3_000 // _BLOCK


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
    for number in _random.sample(range(_BLOCKS), _BLOCKS):
        holder = _bound("127.0.0.1", _PHONES_HELD_FROM + number)
        if holder is not None:
            _held.append(holder)
            first = _PHONES_FROM + _BLOCK * number
            return range(first, first + _BLOCK, 2)
    raise RuntimeError("Too many processes with tests of phones run at the same time")


def _bound(host: str, port: int) -> socket.socket | None:
    one = socket.socket()
    try:
        one.bind((host, port))
    except OSError:
        one.close()
        return None
    return one
