"""The sessions of Windows: which one this is, and what is known of the second seat.

Importing this works on every system.
"""

import ctypes
import os
import sys
from ctypes import wintypes

if sys.platform == "win32":
    import winreg

_NONE = 0xFFFFFFFF
_STATE, _ACTIVE = 8, 0
_VERSION = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
_MAY_ASK, _MAY_END = 0x1000, 0x1
_TICKS_A_SECOND = 10_000_000
_STILL_RUNS = 259


def own_session() -> int:
    session = wintypes.DWORD()
    _kernel().ProcessIdToSessionId(os.getpid(), ctypes.byref(session))
    return session.value


def is_home() -> bool:
    """Whether this is a Windows Home, which has no second seat."""
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _VERSION) as key:
        return str(winreg.QueryValueEx(key, "EditionID")[0]).startswith("Core")


def is_allowed() -> bool:
    """Whether an administrator has switched second seats on for this computer."""
    on = wintypes.BOOL()
    return bool(_sessions().WTSIsChildSessionsEnabled(ctypes.byref(on)) and on.value)


def seat_session() -> int | None:
    """The second seat of this session, when one is signed in."""
    session = wintypes.ULONG()
    found = _sessions().WTSGetChildSessionId(ctypes.byref(session))
    if not found or session.value in (0, _NONE, own_session()):
        return None
    return session.value


def connected_seat() -> int | None:
    """The second seat while something shows it, which its programs need to draw."""
    seat = seat_session()
    if seat is None:
        return None
    data, size = ctypes.c_void_p(), wintypes.DWORD()
    if not _sessions().WTSQuerySessionInformationW(
        *(None, seat, _STATE, ctypes.byref(data), ctypes.byref(size))
    ):
        return None
    state = ctypes.cast(data, ctypes.POINTER(ctypes.c_int))[0]
    _sessions().WTSFreeMemory(data)
    return seat if state == _ACTIVE else None


def sign_out() -> None:
    """End the seat with every program in it; what is not saved is lost."""
    seat = seat_session()
    if seat is not None and seat != _kernel().WTSGetActiveConsoleSessionId():
        if not _sessions().WTSLogoffSession(None, seat, True):
            raise ctypes.WinError(ctypes.get_last_error())


def began(process: int) -> int:
    """When a process started, in seconds since 1601; 0 when there is none."""
    kernel = _kernel()
    if not (handle := kernel.OpenProcess(_MAY_ASK, False, process)):
        return 0
    times = [wintypes.FILETIME() for _ in range(4)]
    code = wintypes.DWORD()
    kernel.GetProcessTimes(handle, *map(ctypes.byref, times))
    kernel.GetExitCodeProcess(handle, ctypes.byref(code))
    kernel.CloseHandle(handle)
    if code.value != _STILL_RUNS:
        return 0
    first = times[0]
    ticks = first.dwHighDateTime << 32 | first.dwLowDateTime
    return ticks // _TICKS_A_SECOND


def end(process: int) -> None:
    kernel = _kernel()
    if handle := kernel.OpenProcess(_MAY_END, False, process):
        kernel.TerminateProcess(handle, 1)
        kernel.CloseHandle(handle)


def language() -> str:
    """The language Windows shows the user, as in ``zh-TW``."""
    name = ctypes.create_unicode_buffer(85)
    number = _kernel().GetUserDefaultUILanguage()
    _kernel().LCIDToLocaleName(number, name, len(name), 0)
    return name.value


def _kernel():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.GetExitCodeProcess.argtypes = [
        *(wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    ]
    kernel.GetProcessTimes.argtypes = [
        *(wintypes.HANDLE, *([ctypes.POINTER(wintypes.FILETIME)] * 4))
    ]
    return kernel


def _sessions():
    sessions = ctypes.WinDLL("wtsapi32", use_last_error=True)
    sessions.WTSFreeMemory.argtypes = [ctypes.c_void_p]
    sessions.WTSLogoffSession.argtypes = [
        *(wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL)
    ]
    return sessions
