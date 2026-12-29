"""Run a program and all it starts on a few cores of Windows, for part of their time."""

import ctypes
import os
import subprocess
from ctypes import wintypes

_ENDS_WITH_US = 0x2000
_LIMITS, _GROUP_AFFINITY, _RATE = 9, 14, 15
_HARD_CAP = 0x1 | 0x4
_SUSPENDED = 0x4


class _Affinity(ctypes.Structure):
    _fields_ = [
        ("mask", ctypes.c_size_t),
        ("group", wintypes.WORD),
        ("reserved", wintypes.WORD * 3),
    ]


class _Limits(ctypes.Structure):
    _fields_ = [
        ("times", ctypes.c_int64 * 2),
        ("flags", wintypes.DWORD),
        ("working_set", ctypes.c_size_t * 2),
        ("processes", wintypes.DWORD),
        ("affinity", ctypes.c_size_t),
        ("classes", wintypes.DWORD * 2),
        ("io", ctypes.c_uint64 * 6),
        ("memory", ctypes.c_size_t * 4),
    ]


def run_in_job(words: list[str], asked, first: int, **given) -> int:
    """Its exit code. ``asked`` has ``cores``, ``group`` and ``rate`` (0: all of it)."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = (
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    )
    kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    job = kernel.CreateJobObjectW(None, None)

    def done(ok: int) -> None:
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())

    def sets(what: int, value) -> None:
        size = ctypes.sizeof(value)
        done(kernel.SetInformationJobObject(job, what, ctypes.byref(value), size))

    done(job)
    sets(_LIMITS, _Limits(flags=_ENDS_WITH_US))
    mask = ((1 << asked.cores) - 1) << first
    sets(_GROUP_AFFINITY, _Affinity(mask=mask, group=asked.group))
    if asked.rate:
        share = asked.cores / os.cpu_count() * asked.rate / 100
        sets(_RATE, (wintypes.DWORD * 2)(_HARD_CAP, max(1, round(10000 * share))))
    flags = subprocess.CREATE_NO_WINDOW | _SUSPENDED
    program = subprocess.Popen(words, creationflags=flags, **given)
    try:
        handle = wintypes.HANDLE(int(program._handle))
        done(kernel.AssignProcessToJobObject(job, handle))
        ctypes.WinDLL("ntdll").NtResumeProcess(handle)
        return program.wait()
    finally:
        kernel.CloseHandle(job)
