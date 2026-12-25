"""Where a worker on the computer of its host finds it."""

import os
import socket
from collections.abc import Callable
from urllib.parse import urlsplit

from kohakuterrarium.utils.network.host_api import is_loopback
from kohakuterrarium.utils.network.lan_address import lan_address

DEFAULT_PORT = 80


def _is_taken(host: str, port: int) -> bool:
    """Whether a program of this computer listens at exactly that address."""
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    try:
        with socket.socket(family, socket.SOCK_STREAM) as probe:
            if os.name != "nt":
                # An ended connection of the port does not count.
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind((host, port))
    except OSError:
        return True
    return False


def address_meant(
    url: str, find_address: Callable[[], str | None] = lan_address
) -> str:
    """The address to use in place of the loopback address ``url``, or "".

    There is one when nothing listens at ``url`` and something does at the same
    port of this computer's address in its network.
    """
    given = urlsplit(url)
    host, port = given.hostname or "", given.port or DEFAULT_PORT
    if not is_loopback(host) or _is_taken("::1" if ":" in host else "127.0.0.1", port):
        return ""
    found = find_address()
    if not found or not _is_taken(found, port):
        return ""
    return f"ws://{f'[{found}]' if ':' in found else found}:{port}"


__all__ = ["address_meant"]
