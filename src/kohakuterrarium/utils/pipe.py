"""What waits in the standard input of this process, without reading any of it."""

import ctypes
import os
import stat
import sys
from typing import Any

if sys.platform == "win32":
    import msvcrt
else:
    import array
    import fcntl
    import termios


def holds_unread_text(stdin: Any) -> bool:
    """Whether ``stdin`` is a pipe with something in it, or a file nobody has begun to read.

    A file that a loop of the shell reads line by line is begun.
    """
    try:
        number = stdin.fileno()
        found = os.fstat(number)
        if stat.S_ISREG(found.st_mode):
            return found.st_size > 0 and os.lseek(number, 0, os.SEEK_CUR) == 0
        return stat.S_ISFIFO(found.st_mode) and _waiting(number) > 0
    except (AttributeError, OSError, ValueError):
        return False


def _waiting(number: int) -> int:
    """How many bytes wait in the pipe with this file descriptor."""
    if sys.platform == "win32":
        waiting = ctypes.c_ulong()
        handle = ctypes.c_void_p(msvcrt.get_osfhandle(number))
        peek = ctypes.windll.kernel32.PeekNamedPipe
        peek(handle, None, 0, None, ctypes.byref(waiting), None)
        return waiting.value
    count = array.array("i", [0])
    fcntl.ioctl(number, termios.FIONREAD, count)
    return count[0]


__all__ = ["holds_unread_text"]
