"""The process that serves the console of a Windows program."""

import ctypes
import os
from ctypes import wintypes

_QUERY_LIMITED_INFORMATION = 0x1000
_PROCESS_CONSOLE_HOST = 49
# Set when the process is attached to a console; the other low bits are flags too.
_ATTACHED = 1
_FLAGS = 3


def _attached_host(pid: int) -> int | None:
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    query = ctypes.WinDLL("ntdll").NtQueryInformationProcess
    query.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.ULONG,
        ctypes.c_void_p,
    ]
    process = kernel32.OpenProcess(_QUERY_LIMITED_INFORMATION, False, pid)
    if not process:
        return None
    try:
        host = ctypes.c_size_t()
        status = query(
            process,
            _PROCESS_CONSOLE_HOST,
            ctypes.byref(host),
            ctypes.sizeof(host),
            None,
        )
    finally:
        kernel32.CloseHandle(process)
    if status != 0 or not host.value & _ATTACHED:
        return None
    return host.value & ~_FLAGS


def console_host_of(pid: int) -> int | None:
    """The host of the console ``pid`` runs in; None without one of its own.

    The console this process runs in is never returned.
    """
    host = _attached_host(pid)
    return None if host in (os.getpid(), _attached_host(os.getpid())) else host
