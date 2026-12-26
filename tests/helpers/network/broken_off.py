"""Clients that are gone before the server has looked at them."""

import socket
import struct
import sys
from contextlib import suppress

# ``SO_LINGER``: the connection is reset when it is closed.
_NO_GOODBYE = struct.pack("hh" if sys.platform == "win32" else "ii", 1, 0)


def break_off(port: int, times: int) -> None:
    """Connect to ``port`` of this computer and reset each connection at once."""
    for _ in range(times):
        with socket.socket() as client:
            client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, _NO_GOODBYE)
            # A listener whose queue is full refuses.
            with suppress(ConnectionRefusedError):
                client.connect(("127.0.0.1", port))
