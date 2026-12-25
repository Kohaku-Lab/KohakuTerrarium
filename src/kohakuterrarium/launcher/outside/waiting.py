"""How long a blocking connection waits."""

import socket

# The longest wait for a connection, whatever a client waits for an answer.
CONNECT_S = 20.0
_LEAST_S = 5.0


def for_each_address(host: str, port: int | None, seconds: float) -> float:
    """The part of ``seconds`` for each address of ``host``, which are tried in turn."""
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        return seconds
    count = len({address[0] for *_, address in found})
    return min(seconds, max(seconds / max(count, 1), _LEAST_S))


__all__ = ["CONNECT_S", "for_each_address"]
