"""Connections to programs of this computer.

Windows asks a port twice more after its first refusal, which takes two seconds.
On this computer the first refusal is the answer.
"""

import asyncio
import ctypes
import socket
import struct
import sys
from contextlib import suppress

LOOPBACK = "127.0.0.1"
_INITIAL_RTO = 0x98000011  # SIO_TCP_INITIAL_RTO
# The usual time of a round trip, and no second try.
_ASK_ONCE = struct.pack("<HBx", 0xFFFF, 0xFE)


async def open_local(
    port: int, **options
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """``asyncio.open_connection`` to ``port`` here, refused at once when it is closed."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.setblocking(False)
        _ask_once(sock)
        await asyncio.get_running_loop().sock_connect(sock, (LOOPBACK, port))
        return await asyncio.open_connection(sock=sock, **options)
    except BaseException:
        sock.close()
        raise


def _ask_once(sock: socket.socket) -> None:
    """Without effect where the system knows no such setting."""
    if sys.platform != "win32":
        return
    done = ctypes.c_ulong()
    with suppress(OSError):
        ctypes.WinDLL("ws2_32").WSAIoctl(
            ctypes.c_size_t(sock.fileno()),
            ctypes.c_ulong(_INITIAL_RTO),
            _ASK_ONCE,
            len(_ASK_ONCE),
            None,
            0,
            ctypes.byref(done),
            None,
            None,
        )


__all__ = ["LOOPBACK", "open_local"]
