"""A file that another program has open."""

import ctypes
import threading
from pathlib import Path

# What a program that syncs leaves to others, and what a scanner does.
MAY_READ, NOTHING = 1, 0


def hold(path: Path, seconds: float, others: int = MAY_READ) -> threading.Timer:
    """Windows: have ``path`` open for ``seconds``, with ``others`` left to the rest."""
    system = ctypes.WinDLL("kernel32")
    system.CreateFileW.restype = ctypes.c_void_p
    handle = system.CreateFileW(str(path), 0x80000000, others, None, 3, 0, None)
    letting_go = threading.Timer(
        seconds, lambda: system.CloseHandle(ctypes.c_void_p(handle))
    )
    letting_go.start()
    return letting_go
