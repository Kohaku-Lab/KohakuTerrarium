"""Rename over a file that another program has open, on Windows."""

import ctypes
import os
from pathlib import Path

# DELETE | SYNCHRONIZE, FILE_SHARE_READ | _WRITE | _DELETE, OPEN_EXISTING,
# FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT
_OPENED = (0x00110000, 7, None, 3, 0x02200000, None)
# FileRenameInfoEx, and FILE_RENAME_FLAG_REPLACE_IF_EXISTS | _POSIX_SEMANTICS
_RENAME, _OVER_OPEN = 22, 3


class _RenameInfo(ctypes.Structure):
    _fields_ = [
        ("flags", ctypes.c_uint32),
        ("root", ctypes.c_void_p),
        ("length", ctypes.c_uint32),
        ("name", ctypes.c_wchar * 1),
    ]


def rename_over_open(source: str | Path, target: str | Path) -> bool:
    """Rename ``source`` to ``target``, which somebody may have open; whether it was done.

    It is not where they share it with nobody, or on a file system that cannot do it.
    """
    source, target = os.path.abspath(source), os.path.abspath(target)
    if os.path.isdir(source) or os.path.isdir(target):
        return False
    system = ctypes.WinDLL("kernel32")
    system.CreateFileW.restype = ctypes.c_void_p
    system.CreateFileW.argtypes = (
        *(ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p),
        *(ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p),
    )
    name = target.encode("utf-16-le")
    start = _RenameInfo.name.offset
    held = ctypes.create_string_buffer(start + len(name) + 2)
    info = _RenameInfo.from_buffer(held)
    info.flags, info.length = _OVER_OPEN, len(name)
    held[start : start + len(name)] = name
    opened = system.CreateFileW(source, *_OPENED)
    if opened == ctypes.c_void_p(-1).value:
        return False
    handle = ctypes.c_void_p(opened)
    try:
        return bool(system.SetFileInformationByHandle(handle, _RENAME, held, len(held)))
    finally:
        system.CloseHandle(handle)


__all__ = ["rename_over_open"]
