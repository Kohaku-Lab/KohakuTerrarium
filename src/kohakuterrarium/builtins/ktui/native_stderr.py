"""What started programs and native code write to the error output, line by line."""

import ctypes
import os
import sys
import threading
from typing import Callable

from kohakuterrarium.utils.stdin_line import decoded

if sys.platform == "win32":
    import msvcrt

_FD = 2
_STD_ERROR_HANDLE = -12
# Seconds the end waits for the last lines; a program that lives on keeps its end open.
_LAST_LINES = 0.5


class _Descriptor:
    """File descriptor 2, which started programs inherit."""

    def __init__(self) -> None:
        self._kept = os.dup(_FD)

    def point_to(self, target: int) -> None:
        os.dup2(target, _FD)
        os.close(target)

    def restore(self) -> None:
        os.dup2(self._kept, _FD)
        os.close(self._kept)


class _WindowsHandle:
    """The error handle that Windows gives to started programs.

    The descriptor stays as it is: Python's own stream for a console works on nothing else.
    """

    def __init__(self) -> None:
        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel.GetStdHandle.restype = ctypes.c_void_p
        self._kernel.SetStdHandle.argtypes = (ctypes.c_uint32, ctypes.c_void_p)
        self._kept = self._kernel.GetStdHandle(_STD_ERROR_HANDLE)
        self._target: int | None = None

    def point_to(self, target: int) -> None:
        self._target = target
        self._kernel.SetStdHandle(_STD_ERROR_HANDLE, msvcrt.get_osfhandle(target))

    def restore(self) -> None:
        self._kernel.SetStdHandle(_STD_ERROR_HANDLE, self._kept)
        if self._target is not None:
            os.close(self._target)


class NativeStderr:
    """Hands the lines that come past Python's ``sys.stderr`` to ``on_line``, from a thread."""

    def __init__(self, on_line: Callable[[str], None]) -> None:
        self._on_line = on_line
        self._output: _Descriptor | _WindowsHandle | None = None
        self._reader: threading.Thread | None = None

    def take(self) -> None:
        """Takes the error output until :meth:`give_back`; without one it does nothing."""
        try:
            output = _WindowsHandle() if sys.platform == "win32" else _Descriptor()
        except OSError:
            return
        source, target = os.pipe()
        output.point_to(target)
        self._output = output
        self._reader = threading.Thread(
            target=self._read, args=(source,), name="native-stderr", daemon=True
        )
        self._reader.start()

    def give_back(self) -> None:
        """Ends the taking, once the lines written so far have been handed on."""
        if self._output is not None:
            self._output.restore()
            self._output = None
            self._reader.join(_LAST_LINES)

    def _read(self, source: int) -> None:
        with open(source, "rb") as lines:
            for line in lines:
                if text := decoded(line).strip():
                    self._on_line(text)
