"""Ports for servers that a test starts, also again after it ended them."""

import random
import socket

# Below what Linux, macOS and Windows give to outgoing connections.
_PORTS = range(20_000, 32_000)
_random = random.SystemRandom()


def free_port(host: str = "127.0.0.1") -> int:
    """A port of ``host`` that stays free while its server is away."""
    return free_ports(1, host)[0]


def free_ports(count: int, host: str = "127.0.0.1") -> tuple[int, ...]:
    """Different ports of ``host`` that nobody uses."""
    found: list[int] = []
    while len(found) < count:
        port = _random.choice(_PORTS)
        if port not in found and _is_free(host, port):
            found.append(port)
    return tuple(found)


def _is_free(host: str, port: int) -> bool:
    with socket.socket() as probe:
        try:
            probe.bind((host, port))
        except OSError:
            return False
    return True
