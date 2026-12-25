"""Windows refuses a connect to a closed port of this computer at once, as others do.

Its sockets otherwise ask twice more, which takes two seconds. Everything that asks
whether a server answers yet is slowed by that, and no test is about it.
"""

import ctypes
import struct
import sys

_INITIAL_RTO = 0x98000011  # SIO_TCP_INITIAL_RTO
# The default time of a round trip, and no second try.
_ASK_ONCE = struct.pack("<HBx", 0xFFFF, 0xFE)


def ask_once(sock) -> None:
    """Have ``sock`` take the first refusal of a port for an answer."""
    if sys.platform != "win32":
        return
    done = ctypes.c_ulong()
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
