"""Windows only: processes that end together with this one, or with their command."""

import ctypes
import functools
import weakref
from ctypes import wintypes
from typing import Any

# A process made with this flag does nothing until it is resumed.
CREATE_SUSPENDED = 0x4
_KILL_ON_CLOSE = 0x2000
_EXTENDED_LIMITS = 9
_ACCOUNTING = 1
# The rights to take a process into a job, to end it and to resume it.
_JOB_ACCESS = 0x0100 | 0x0001 | 0x0800


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimits),
        ("IoInfo", ctypes.c_uint64 * 6),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class _Accounting(ctypes.Structure):
    _fields_ = [
        ("Times", ctypes.c_int64 * 4),
        ("TotalPageFaultCount", wintypes.DWORD),
        ("TotalProcesses", wintypes.DWORD),
        ("ActiveProcesses", wintypes.DWORD),
        ("TotalTerminatedProcesses", wintypes.DWORD),
    ]


@functools.cache
def _kernel32() -> Any:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = wintypes.HANDLE
    kernel.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    kernel.CreateJobObjectW.restype = handle
    kernel.GetCurrentProcess.restype = handle
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = handle
    kernel.CloseHandle.argtypes = (handle,)
    kernel.SetInformationJobObject.argtypes = (
        *(handle, ctypes.c_int, ctypes.c_void_p),
        wintypes.DWORD,
    )
    kernel.QueryInformationJobObject.argtypes = (
        *(handle, ctypes.c_int, ctypes.c_void_p),
        *(wintypes.DWORD, ctypes.c_void_p),
    )
    kernel.AssignProcessToJobObject.argtypes = (handle, handle)
    kernel.TerminateJobObject.argtypes = (handle, wintypes.UINT)
    return kernel


@functools.cache
def _ntdll() -> Any:
    library = ctypes.WinDLL("ntdll")
    library.NtResumeProcess.argtypes = (wintypes.HANDLE,)
    return library


class ProcessJob:
    """A command and everything it starts, at whatever moment.

    No process can leave: the shell of Git for Windows moves its children out of a
    job that allows it. Forgetting the job ends nothing.
    """

    def __init__(self) -> None:
        self._handle = _kernel32().CreateJobObjectW(None, None)
        if not self._handle:
            raise ctypes.WinError(ctypes.get_last_error())
        weakref.finalize(self, _kernel32().CloseHandle, self._handle)

    def terminate(self) -> None:
        """End every process of the job."""
        _kernel32().TerminateJobObject(self._handle, 1)

    def running(self) -> int:
        """How many processes of the job have not ended."""
        found = _Accounting()
        known = _kernel32().QueryInformationJobObject(
            *(self._handle, _ACCOUNTING, ctypes.byref(found), ctypes.sizeof(found)),
            None,
        )
        return found.ActiveProcesses if known else 0


def resume_in_job(pid: int) -> ProcessJob | None:
    """Let the suspended process ``pid`` run, inside a job of its own.

    ``None`` when Windows refuses the job; the process runs all the same.

    Raises:
        OSError: The process cannot be resumed.
    """
    kernel = _kernel32()
    process = kernel.OpenProcess(_JOB_ACCESS, False, pid)
    if not process:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        try:
            job = ProcessJob()
            if not kernel.AssignProcessToJobObject(job._handle, process):
                job = None
        except OSError:
            job = None
        if _ntdll().NtResumeProcess(process):
            raise OSError(f"Windows did not let process {pid} run")
        return job
    finally:
        kernel.CloseHandle(process)


def join_own_job() -> None:
    """Put this process and its later children into a job that ends with this process.

    Whatever ends it ends them too, also those whose own parent is gone.
    """
    kernel = _kernel32()
    limits = _ExtendedLimits()
    limits.BasicLimitInformation.LimitFlags = _KILL_ON_CLOSE
    # The handle stays open until the process ends, which closes the job.
    job = kernel.CreateJobObjectW(None, None)
    if not (
        job
        and kernel.SetInformationJobObject(
            job, _EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits)
        )
        and kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess())
    ):
        raise ctypes.WinError(ctypes.get_last_error())
