"""Whether a stream of the process is a terminal."""

import ctypes
import os
import sys
from typing import Any

if sys.platform == "win32":
    import msvcrt


def is_terminal(stream: Any) -> bool:
    """Whether ``stream`` is a terminal; the ``NUL`` of Windows, which calls itself one,
    is none."""
    try:
        if stream is None or not stream.isatty():
            return False
    except (AttributeError, OSError, ValueError):
        return False
    return os.name != "nt" or _has_console(stream)


def _has_console(stream: Any) -> bool:
    try:
        handle = msvcrt.get_osfhandle(stream.fileno())
    except (AttributeError, OSError, ValueError):
        # A stand-in without a file of its own answers for itself.
        return True
    mode = ctypes.c_ulong()
    kernel = ctypes.windll.kernel32
    return bool(kernel.GetConsoleMode(ctypes.c_void_p(handle), ctypes.byref(mode)))
