"""A drive that is pulled out and comes back: open files on it are dead for good."""

import ctypes
import logging
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

try:
    import fcntl
except ImportError:
    fcntl = None

_MOST_HANDLES = 1 << 16
_TRIES = 64


def _kill_windows(folder: str) -> int:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = ctypes.c_void_p
    kernel.GetFinalPathNameByHandleW.argtypes = [handle, ctypes.c_wchar_p] + [
        ctypes.c_ulong
    ] * 2
    kernel.GetFileType.argtypes = [handle]
    # Its calls keep the GIL.
    alone = ctypes.PyDLL("kernel32")
    alone.CloseHandle.argtypes = [handle]
    alone.CreateEventW.argtypes = [handle, ctypes.c_int, ctypes.c_int, handle]
    alone.CreateEventW.restype = handle
    killed = 0
    name = ctypes.create_unicode_buffer(4096)
    for number in range(4, _MOST_HANDLES, 4):
        # FILE_TYPE_DISK
        if kernel.GetFileType(number) != 1:
            continue
        if not kernel.GetFinalPathNameByHandleW(number, name, 4096, 0):
            continue
        if not name.value.lower().startswith("\\\\?\\" + folder.lower() + "\\"):
            continue
        # Something that is no file takes the number, so that no other file gets it. No
        # other thread of Python comes in between, or it would lose a file of its own.
        alone.CloseHandle(number)
        for _ in range(_TRIES):
            if alone.CreateEventW(None, 1, 0, None) == number:
                break
        killed += 1
    return killed


def _path_of(number: int) -> str:
    if sys.platform == "darwin":
        return fcntl.fcntl(number, 50, bytes(1024)).rstrip(b"\0").decode()
    return os.readlink(f"/proc/self/fd/{number}")


def _kill_posix(folder: str) -> int:
    read, write = os.pipe()
    killed = 0
    listed = "/dev/fd" if sys.platform == "darwin" else "/proc/self/fd"
    for number in map(int, os.listdir(listed)):
        try:
            path = _path_of(number)
        except OSError:
            continue
        if path.startswith(folder + "/"):
            os.dup2(read, number)
            killed += 1
    os.close(read)
    os.close(write)
    return killed


@contextmanager
def errors_as_text() -> Iterator[None]:
    """Records of the log keep an error as text, and with it nothing that it had open.

    A dead file that somebody still holds spoils its next opening on Linux.
    """
    make = logging.getLogRecordFactory()

    def record(*args, **kwargs) -> logging.LogRecord:
        made = make(*args, **kwargs)
        if made.exc_info:
            made.exc_text = logging.Formatter().formatException(made.exc_info)
            made.exc_info = None
        return made

    logging.setLogRecordFactory(record)
    try:
        yield
    finally:
        logging.setLogRecordFactory(make)


def kill_open_files(folder: Path) -> None:
    """What this process has open in ``folder`` is dead from now on."""
    real = os.path.realpath(folder)
    kill = _kill_windows if os.name == "nt" else _kill_posix
    assert kill(real), "nothing on the drive was open"


@contextmanager
def drive_away(folder: Path) -> Iterator[None]:
    """``folder`` is not there inside the block, and what this process had open on it is dead."""
    kill_open_files(folder)
    away = folder.with_name(folder.name + ".away")
    folder.rename(away)
    try:
        yield
    finally:
        away.rename(folder)
