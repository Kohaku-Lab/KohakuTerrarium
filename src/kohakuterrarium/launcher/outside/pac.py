"""The script with which Windows chooses a proxy, as many companies set one."""

import ctypes
import sys

_NO_PROXY = 1
_NAMED_PROXY = 3
_BY_ADDRESS = 2
_WAIT_MS = 5000


class _Config(ctypes.Structure):
    _fields_ = [
        ("detect", ctypes.c_int),
        ("script", ctypes.c_void_p),
        ("proxy", ctypes.c_void_p),
        ("bypass", ctypes.c_void_p),
    ]


class _Options(ctypes.Structure):
    _fields_ = [
        ("flags", ctypes.c_uint32),
        ("detect", ctypes.c_uint32),
        ("script", ctypes.c_wchar_p),
        ("reserved", ctypes.c_void_p),
        ("reserved_number", ctypes.c_uint32),
        ("sign_in", ctypes.c_int),
    ]


class _Info(ctypes.Structure):
    _fields_ = [
        ("access", ctypes.c_uint32),
        ("proxy", ctypes.c_void_p),
        ("bypass", ctypes.c_void_p),
    ]


def _library():
    http = ctypes.WinDLL("winhttp")
    http.WinHttpOpen.restype = ctypes.c_void_p
    http.WinHttpOpen.argtypes = [
        *(ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_wchar_p),
        *(ctypes.c_wchar_p, ctypes.c_uint32),
    ]
    http.WinHttpSetTimeouts.argtypes = [ctypes.c_void_p, *[ctypes.c_int] * 4]
    http.WinHttpCloseHandle.argtypes = [ctypes.c_void_p]
    http.WinHttpGetProxyForUrl.argtypes = [
        *(ctypes.c_void_p, ctypes.c_wchar_p),
        *(ctypes.POINTER(_Options), ctypes.POINTER(_Info)),
    ]
    return http


def _taken(place: int | None) -> str:
    """The text that Windows allocated at ``place``, which is given back."""
    if not place:
        return ""
    text = ctypes.wstring_at(place)
    free = ctypes.WinDLL("kernel32").GlobalFree
    free.argtypes, free.restype = [ctypes.c_void_p], ctypes.c_void_p
    free(place)
    return text


def script() -> str:
    """The address of the script set in Windows, or ``""``."""
    if sys.platform != "win32":
        return ""
    config = _Config()
    if not _library().WinHttpGetIEProxyConfigForCurrentUser(ctypes.byref(config)):
        return ""
    found = _taken(config.script)
    _taken(config.proxy)
    _taken(config.bypass)
    return found


def answer(address: str, url: str) -> str:
    """The proxy that the script at ``address`` names for ``url``, or ``""``; blocks."""
    http = _library()
    session = http.WinHttpOpen("KohakuTerrarium", _NO_PROXY, None, None, 0)
    if not session:
        return ""
    try:
        http.WinHttpSetTimeouts(session, *[_WAIT_MS] * 4)
        options, info = _Options(flags=_BY_ADDRESS, script=address, sign_in=1), _Info()
        if not http.WinHttpGetProxyForUrl(
            session, url, ctypes.byref(options), ctypes.byref(info)
        ):
            return ""
        named, _ = _taken(info.proxy), _taken(info.bypass)
        return named.replace(";", " ").split()[0] if _is_named(info, named) else ""
    finally:
        http.WinHttpCloseHandle(session)


def _is_named(info: _Info, named: str) -> bool:
    return info.access == _NAMED_PROXY and bool(named.strip(" ;"))


__all__ = ["answer", "script"]
