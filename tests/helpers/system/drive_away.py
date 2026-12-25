"""A drive that is pulled out and comes back: open files on it are dead for good."""

import ctypes
import logging
import os
import platform
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

try:
    import fcntl
except ImportError:
    fcntl = None

_MOST_HANDLES = 1 << 16
_TRIES = 256
_HANDLE = ctypes.c_void_p
_IS_X64 = platform.machine() == "AMD64"
_FILE_TYPE_DISK = 1
# DUPLICATE_SAME_ACCESS, TH32CS_SNAPTHREAD, THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT
_SAME_ACCESS, _THREADS, _MAY_STOP = 2, 4, 2 | 8


class _ThreadEntry(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_ulong),
        ("usage", ctypes.c_ulong),
        ("thread", ctypes.c_ulong),
        ("process", ctypes.c_ulong),
        ("priorities", ctypes.c_long * 2),
        ("flags", ctypes.c_ulong),
    ]


def _open_windows(folder: str) -> list[tuple[int, int]]:
    """Each handle on a file in ``folder``, with a second one on the same file."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = _HANDLE
    here = _HANDLE(kernel.GetCurrentProcess())
    begin = "\\\\?\\" + folder.lower() + "\\"
    name = ctypes.create_unicode_buffer(4096)
    found = []
    # All numbers first, or the second handles would be found as well.
    numbers = [
        number
        for number in range(4, _MOST_HANDLES, 4)
        if kernel.GetFileType(_HANDLE(number)) == _FILE_TYPE_DISK
    ]
    for number in numbers:
        # Its owner may close it at any time; the second one stays.
        second = _HANDLE()
        if not kernel.DuplicateHandle(
            here, _HANDLE(number), here, ctypes.byref(second), 0, 0, _SAME_ACCESS
        ):
            continue
        length = kernel.GetFinalPathNameByHandleW(second, name, len(name), 0)
        if length and name.value.lower().startswith(begin):
            found.append((number, second.value))
        else:
            kernel.CloseHandle(second)
    return found


@contextmanager
def _others_stopped() -> Iterator[None]:
    """No other thread of this process runs inside, also none that is not Python's."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    for call in (kernel.OpenThread, kernel.CreateToolhelp32Snapshot):
        call.restype = _HANDLE
    entry = _ThreadEntry(dwSize=ctypes.sizeof(_ThreadEntry))
    snapshot = _HANDLE(kernel.CreateToolhelp32Snapshot(_THREADS, 0))
    threads = []
    more = kernel.Thread32First(snapshot, ctypes.byref(entry))
    while more:
        if entry.process == os.getpid() and entry.thread != kernel.GetCurrentThreadId():
            threads.append(_HANDLE(kernel.OpenThread(_MAY_STOP, 0, entry.thread)))
        more = kernel.Thread32Next(snapshot, ctypes.byref(entry))
    kernel.CloseHandle(snapshot)
    threads = [thread for thread in threads if thread.value]
    context = (ctypes.c_byte * 2048)()
    at = -ctypes.addressof(context) % 16
    flags_at, flags = (0x30, 0x100001) if _IS_X64 else (0, 0x400001)
    ctypes.c_ulong.from_buffer(context, at + flags_at).value = flags
    registers = ctypes.byref(context, at)
    # Looking a function up may wait for a thread that stands already.
    alone = ctypes.PyDLL("kernel32")
    stop, look, go_on = alone.SuspendThread, alone.GetThreadContext, alone.ResumeThread
    try:
        for thread in threads:
            stop(thread)
            # Returns once the thread stands.
            look(thread, registers)
        yield
    finally:
        for thread in threads:
            go_on(thread)
        for thread in threads:
            kernel.CloseHandle(thread)


class _Exchange:
    """Has an event take the number of an open file, so that no other object gets it."""

    def __init__(self) -> None:
        kernel = ctypes.PyDLL("kernel32")
        self._is_same = ctypes.PyDLL("kernelbase").CompareObjectHandles
        self._close = kernel.CloseHandle
        self._make = kernel.CreateEventW
        self._make.restype = _HANDLE
        # Events that got other numbers.
        self.extra: list[int] = []
        # Memory that is taken while the other threads stand may be behind a lock of one
        # of them, so everything is used once before.
        event = self._make(None, 1, 0, None)
        if self.all([(event, event)]):
            self.extra.append(event)

    def all(self, pairs: list[tuple[int, int]]) -> int:
        """How many of the ``pairs`` of one file were still open and are dead now."""
        killed = 0
        for number, second in pairs:
            if not self._is_same(_HANDLE(number), _HANDLE(second)):
                continue
            self._close(_HANDLE(number))
            for _ in range(_TRIES):
                if (made := self._make(None, 1, 0, None)) == number:
                    killed += 1
                    break
                self.extra.append(made)
        return killed


def _kill_windows(folder: str) -> int:
    pairs, exchange = _open_windows(folder), _Exchange()
    with _others_stopped():
        killed = exchange.all(pairs)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    for number in [*exchange.extra, *(second for _, second in pairs)]:
        kernel.CloseHandle(_HANDLE(number))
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


def _kill(folder: Path) -> int:
    real = os.path.realpath(folder)
    return _kill_windows(real) if os.name == "nt" else _kill_posix(real)


def kill_open_files(folder: Path) -> None:
    """What this process has open in ``folder`` is dead from now on."""
    assert _kill(folder), "nothing on the drive was open"


def _take_away(folder: Path, away: Path) -> None:
    """Rename ``folder``; also what another thread opens in it meanwhile is dead then."""
    kill_open_files(folder)
    for _ in range(_TRIES):
        try:
            folder.rename(away)
            break
        except PermissionError:
            # Windows moves no folder that has an open file.
            _kill(folder)
    else:
        raise AssertionError(f"{folder} did not go away")
    if os.name != "nt":
        _kill(away)


@contextmanager
def drive_away(folder: Path) -> Iterator[None]:
    """``folder`` is not there inside the block, and what this process had open on it is dead."""
    away = folder.with_name(folder.name + ".away")
    _take_away(folder, away)
    try:
        yield
    finally:
        away.rename(folder)
