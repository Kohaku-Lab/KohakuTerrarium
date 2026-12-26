"""Windows only: one process asks another one of the same user to end in order.

A process without a console gets no Ctrl+C there, and ``taskkill`` lets it save nothing.
"""

import ctypes
import threading
import uuid
from collections.abc import Callable
from ctypes import wintypes

_MAY_SET = 0x0002
_FOREVER = 0xFFFFFFFF


def _kernel() -> "ctypes.WinDLL":
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    for function in (kernel.CreateEventW, kernel.OpenEventW):
        function.restype = wintypes.HANDLE
    kernel.CreateEventW.argtypes = (
        ctypes.c_void_p,
        wintypes.BOOL,
        wintypes.BOOL,
        wintypes.LPCWSTR,
    )
    kernel.OpenEventW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    for function in (kernel.SetEvent, kernel.CloseHandle):
        function.argtypes = (wintypes.HANDLE,)
    return kernel


class StopEvent:
    """What the process that can be asked has; others reach it by ``name``."""

    def __init__(self) -> None:
        self.name = f"Local\\KohakuTerrarium-stop-{uuid.uuid4().hex}"
        # The handle stays open until the process ends.
        self._handle = _kernel().CreateEventW(None, True, False, self.name)
        if not self._handle:
            raise ctypes.WinError(ctypes.get_last_error())

    def wait(self) -> None:
        """Return once somebody asks (requires blocking)."""
        _kernel().WaitForSingleObject(self._handle, _FOREVER)

    def tell(self, asked: Callable[[], None]) -> None:
        """Call ``asked`` in a thread of its own once somebody asks."""

        def wait() -> None:
            self.wait()
            asked()

        threading.Thread(target=wait, daemon=True, name="kt-stop").start()


def ask_to_stop(name: str) -> bool:
    """Ask the process that has the event ``name``; False when there is none."""
    kernel = _kernel()
    handle = kernel.OpenEventW(_MAY_SET, False, name)
    if not handle:
        return False
    try:
        return bool(kernel.SetEvent(handle))
    finally:
        kernel.CloseHandle(handle)


__all__ = ["StopEvent", "ask_to_stop"]
