"""The end of the pipe in the seat, which offers it to KohakuTerrarium."""

import _winapi
import ctypes
from ctypes import wintypes
from multiprocessing.connection import PipeConnection

BUFFER_BYTES = 1 << 20
_MESSAGES = 0x4 | 0x2
_NOT_FROM_THE_NETWORK = 0x8
_OVERLAPPED, _FIRST = 0x40000000, 0x00080000
_QUERY, _USER = 0x8, 1
_REVISION = 1


class _Security(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("descriptor", ctypes.c_void_p),
        ("inherit", wintypes.BOOL),
    ]


def wait_for_kt(name: str, first: bool = True) -> PipeConnection:
    """Offer the pipe to this user alone, and wait until KohakuTerrarium has opened it.

    ``first`` fails when any other program offers a pipe of this name.
    """
    security = _only_this_user()
    pipe = _winapi.CreateNamedPipe(
        name,
        _winapi.PIPE_ACCESS_DUPLEX | _OVERLAPPED | (_FIRST if first else 0),
        _MESSAGES | _winapi.PIPE_WAIT | _NOT_FROM_THE_NETWORK,
        *(_winapi.PIPE_UNLIMITED_INSTANCES, BUFFER_BYTES, BUFFER_BYTES, 0),
        ctypes.addressof(security),
    )
    try:
        _winapi.ConnectNamedPipe(pipe, overlapped=True).GetOverlappedResult(True)
    except OSError as exc:
        # a caller that has left already is one whose line ends at once
        if exc.winerror != _winapi.ERROR_NO_DATA:
            _winapi.CloseHandle(pipe)
            raise
    return PipeConnection(pipe)


def caller_of(connection: PipeConnection) -> int:
    """The process at the other end."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetNamedPipeClientProcessId.argtypes = [
        *(wintypes.HANDLE, ctypes.POINTER(wintypes.ULONG))
    ]
    process = wintypes.ULONG()
    if not kernel.GetNamedPipeClientProcessId(
        connection.fileno(), ctypes.byref(process)
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    return process.value


def _only_this_user() -> _Security:
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    text = f"D:P(A;;GA;;;{_user_sid(advapi)})"
    security = _Security(ctypes.sizeof(_Security), None, False)
    made = advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        text, _REVISION, ctypes.byref(security, _Security.descriptor.offset), None
    )
    if not made:
        raise ctypes.WinError(ctypes.get_last_error())
    return security


def _user_sid(advapi) -> str:
    advapi.OpenProcessToken.argtypes = [
        *(wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)),
    ]
    advapi.GetTokenInformation.argtypes = [
        *(wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD),
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi.ConvertSidToStringSidW.argtypes = [
        *(ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)),
    ]
    token, size = wintypes.HANDLE(), wintypes.DWORD()
    if not advapi.OpenProcessToken(
        _winapi.GetCurrentProcess(), _QUERY, ctypes.byref(token)
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        data = ctypes.create_string_buffer(256)
        text = wintypes.LPWSTR()
        read = advapi.GetTokenInformation(
            token, _USER, data, len(data), ctypes.byref(size)
        )
        sid = ctypes.cast(data, ctypes.POINTER(ctypes.c_void_p))[0]
        if not read or not advapi.ConvertSidToStringSidW(sid, ctypes.byref(text)):
            raise ctypes.WinError(ctypes.get_last_error())
        return text.value
    finally:
        _winapi.CloseHandle(token.value)
