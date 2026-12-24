"""The environment a program gets that the user starts from the Start menu."""

import ctypes
import sys
from ctypes import wintypes

_ASK = 0x8
# Kept from the environment of KohakuTerrarium; the rest may hold keys.
KEPT = (
    *("PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "OS"),
    *("USERPROFILE", "USERNAME", "USERDOMAIN", "HOMEDRIVE", "HOMEPATH", "PUBLIC"),
    *("APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "ALLUSERSPROFILE", "TEMP", "TMP"),
    *("PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "COMMONPROGRAMFILES"),
    *("COMMONPROGRAMFILES(X86)", "COMMONPROGRAMW6432", "PSMODULEPATH"),
    *("COMPUTERNAME", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE"),
)
# Those that a shell or a virtual environment around KohakuTerrarium changes.
CHANGED_BY_SHELLS = ("PATH", "PATHEXT", "PSMODULEPATH")


def of_a_shell_undone(environment: dict[str, str]) -> dict[str, str]:
    """``environment`` with the user's own search paths, as Windows has them stored."""
    if sys.platform != "win32" or not (stored := _stored()):
        return environment
    kept = {k: v for k, v in environment.items() if k.upper() not in CHANGED_BY_SHELLS}
    return kept | {k: v for k, v in stored.items() if k in CHANGED_BY_SHELLS}


def _stored() -> dict[str, str]:
    """The variables of a fresh sign-in, with names in capitals; empty on a failure."""
    kernel = ctypes.WinDLL("kernel32")
    rights, users = ctypes.WinDLL("advapi32"), ctypes.WinDLL("userenv")
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    rights.OpenProcessToken.argtypes = [
        *(wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE))
    ]
    users.CreateEnvironmentBlock.argtypes = [
        *(ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.BOOL)
    ]
    users.DestroyEnvironmentBlock.argtypes = [ctypes.c_void_p]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    token, block = wintypes.HANDLE(), ctypes.c_void_p()
    if not rights.OpenProcessToken(
        kernel.GetCurrentProcess(), _ASK, ctypes.byref(token)
    ):
        return {}
    try:
        if not users.CreateEnvironmentBlock(ctypes.byref(block), token, False):
            return {}
        return _parsed(block.value)
    finally:
        if block:
            users.DestroyEnvironmentBlock(block)
        kernel.CloseHandle(token)


def _parsed(address: int) -> dict[str, str]:
    """``NAME=value`` texts one after the other, with an empty one at the end."""
    found = {}
    while text := ctypes.wstring_at(address):
        name, _, value = text.partition("=")
        if name:
            found[name.upper()] = value
        address += (len(text) + 1) * ctypes.sizeof(ctypes.c_wchar)
    return found
