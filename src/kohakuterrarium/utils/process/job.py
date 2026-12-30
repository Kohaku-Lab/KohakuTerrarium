"""Windows only: processes that end together with this one, or with their command."""

import ctypes
import functools
import itertools
import threading
import time
import weakref
from ctypes import wintypes
from typing import Any

# A process made with this flag does nothing until it is resumed.
CREATE_SUSPENDED = 0x4
_KILL_ON_CLOSE = 0x2000
_MAY_LEAVE = 0x800
_ACCOUNTING = 1
_PROCESS_LIST = 3
_MOST_PROCESSES = 4096
_NEWS_PORT = 7
_EXTENDED_LIMITS = 9
_NEW_PROCESS = 6
_ENDED = (7, 8)
_FOREVER = 0xFFFFFFFF
# The rights to take a process into a job, to end it, to resume it and to ask about it.
_JOB_ACCESS = 0x0100 | 0x0001 | 0x0800 | 0x1000
_SYNCHRONIZE = 0x100000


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


class _Processes(ctypes.Structure):
    _fields_ = [
        ("Assigned", wintypes.DWORD),
        ("Listed", wintypes.DWORD),
        ("Ids", ctypes.c_size_t * _MOST_PROCESSES),
    ]


class _NewsPort(ctypes.Structure):
    _fields_ = [("Key", ctypes.c_void_p), ("Port", wintypes.HANDLE)]


@functools.cache
def _kernel32() -> Any:
    """Calls that end at once, so none of them lets another Python thread run."""
    kernel = ctypes.PyDLL("kernel32", use_last_error=True)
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
    kernel.TerminateProcess.argtypes = (handle, wintypes.UINT)
    kernel.IsProcessInJob.argtypes = (handle, handle, ctypes.c_void_p)
    kernel.CreateIoCompletionPort.argtypes = (
        *(handle, handle, ctypes.c_size_t),
        wintypes.DWORD,
    )
    kernel.CreateIoCompletionPort.restype = handle
    return kernel


@functools.cache
def _ntdll() -> Any:
    library = ctypes.WinDLL("ntdll")
    library.NtResumeProcess.argtypes = (wintypes.HANDLE,)
    return library


def _create_job(limits: int = 0) -> int:
    kernel = _kernel32()
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise ctypes.WinError(ctypes.get_last_error())
    if limits and not _set_limits(job, limits):
        error = ctypes.WinError(ctypes.get_last_error())
        kernel.CloseHandle(job)
        raise error
    return job


def _set_limits(job: int, flags: int) -> bool:
    limits = _ExtendedLimits()
    limits.BasicLimitInformation.LimitFlags = flags
    return bool(
        _kernel32().SetInformationJobObject(
            job, _EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits)
        )
    )


def _forget(job: int, inner: int) -> None:
    """Let go of a command: what still runs goes on, and may leave."""
    _set_limits(job, _MAY_LEAVE)
    _kernel32().CloseHandle(inner)
    _kernel32().CloseHandle(job)


class ProcessJob:
    """A command and everything it starts, at whatever moment.

    A program that asks to leave its job gets its wish, but leaves only an inner
    job; the outer one keeps it. Forgetting the job ends nothing. With
    :meth:`end_with_us` all of it ends with this process, however that ends, for as
    long as the command itself runs; what it leaves behind goes on.
    """

    def __init__(self) -> None:
        self._handle = _create_job()
        try:
            self._inner = _create_job(_MAY_LEAVE)
        except OSError:
            _kernel32().CloseHandle(self._handle)
            raise
        self._command = 0
        weakref.finalize(self, _forget, self._handle, self._inner)
        _tell_of_processes(self)

    def take(self, process: int) -> bool:
        """Take in the process with this handle; False when Windows refuses."""
        if not _kernel32().AssignProcessToJobObject(self._handle, process):
            return False
        self.let_leave(process)
        return True

    def end_with_us(self, command: int = 0) -> None:
        """Have the job end with this process, until the process ``command`` has ended.

        Without one that holds as long as this object lives.
        """
        self._command = command
        # Only this process has a handle, and the system closes it.
        _set_limits(self._handle, _KILL_ON_CLOSE)

    def ended(self, pid: int) -> None:
        """Hear that a process of the job has ended."""
        if pid == self._command:
            _set_limits(self._handle, 0)

    def let_leave(self, process: int) -> None:
        """Put a process of the job (back) into the inner job; no other process."""
        ours = wintypes.BOOL()
        kernel = _kernel32()
        kernel.IsProcessInJob(process, self._handle, ctypes.byref(ours))
        if ours:
            kernel.AssignProcessToJobObject(self._inner, process)

    def terminate(self) -> None:
        """End every process of the job."""
        _kernel32().TerminateJobObject(self._handle, 1)

    def end_whole(self, seconds: float) -> None:
        """End every process and wait until the files they had open are free; blocks.

        The job counts a process no more a moment before Windows closes its files.
        """
        kernel, until = _kernel32(), time.monotonic() + seconds
        # Other threads of Python go on during this one.
        wait = ctypes.WinDLL("kernel32").WaitForSingleObject
        wait.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        opened = (kernel.OpenProcess(_SYNCHRONIZE, False, p) for p in self.processes())
        processes = [process for process in opened if process]
        self.terminate()
        for process in processes:
            left = max(0.0, until - time.monotonic())
            wait(process, int(left * 1000))
            kernel.CloseHandle(process)

    def processes(self) -> set[int]:
        """The ids of the processes of the job that have not ended."""
        found = _Processes()
        _kernel32().QueryInformationJobObject(
            *(self._handle, _PROCESS_LIST, ctypes.byref(found), ctypes.sizeof(found)),
            None,
        )
        return set(found.Ids[: found.Listed])

    def end(self, pid: int) -> None:
        """End the process ``pid`` if it is one of the job."""
        kernel = _kernel32()
        process = kernel.OpenProcess(_JOB_ACCESS, False, pid)
        if not process:
            return
        ours = wintypes.BOOL()
        kernel.IsProcessInJob(process, self._handle, ctypes.byref(ours))
        if ours:
            kernel.TerminateProcess(process, 1)
        kernel.CloseHandle(process)

    def running(self) -> int:
        """How many processes of the job have not ended."""
        found = _Accounting()
        known = _kernel32().QueryInformationJobObject(
            *(self._handle, _ACCOUNTING, ctypes.byref(found), ctypes.sizeof(found)),
            None,
        )
        return found.ActiveProcesses if known else 0


_keys = itertools.count(1)
_told: weakref.WeakValueDictionary[int, ProcessJob] = weakref.WeakValueDictionary()


@functools.cache
def _news_port() -> int:
    """The port that hears of the processes of every job."""
    port = _kernel32().CreateIoCompletionPort(wintypes.HANDLE(-1), None, 0, 1)
    if not port:
        raise ctypes.WinError(ctypes.get_last_error())
    threading.Thread(
        target=_hear_news, args=(port,), name="kt-process-jobs", daemon=True
    ).start()
    return port


def _tell_of_processes(job: ProcessJob) -> None:
    key = next(_keys)
    _told[key] = job
    news = _NewsPort(key, _news_port())
    _kernel32().SetInformationJobObject(
        job._handle, _NEWS_PORT, ctypes.byref(news), ctypes.sizeof(news)
    )


def _hear_news(port: int) -> None:
    """Take in what the jobs tell of their processes, for as long as KT runs."""
    wait = ctypes.WinDLL("kernel32").GetQueuedCompletionStatus
    take = _kernel32().GetQueuedCompletionStatus
    wait.argtypes = take.argtypes = (
        *(wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p),
        wintypes.DWORD,
    )
    kind, key, pid = wintypes.DWORD(), ctypes.c_size_t(), ctypes.c_size_t()
    news = (ctypes.byref(kind), ctypes.byref(key), ctypes.byref(pid))
    while wait(port, *news, _FOREVER):
        _heed(kind.value, key.value, pid.value)
        # What has come meanwhile, without waiting for Python's lock again.
        while take(port, *news, 0):
            _heed(kind.value, key.value, pid.value)


def _heed(kind: int, key: int, pid: int) -> None:
    """Put a new process of a job into its inner job, and tell the job of one that ended."""
    if (job := _told.get(key)) is None:
        return
    if kind in _ENDED:
        job.ended(pid)
    if kind != _NEW_PROCESS:
        return
    process = _kernel32().OpenProcess(_JOB_ACCESS, False, pid)
    if process:
        job.let_leave(process)
        _kernel32().CloseHandle(process)


def resume_in_job(
    pid: int, *, ends_with_us: bool = False, leaves_nothing: bool = False
) -> ProcessJob | None:
    """Let the suspended process ``pid`` run, inside a job of its own.

    ``ends_with_us``: see :meth:`ProcessJob.end_with_us`; with ``leaves_nothing`` also
    what the process leaves behind.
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
            if not job.take(process):
                job = None
            elif ends_with_us:
                job.end_with_us(0 if leaves_nothing else pid)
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
    # The handle stays open until the process ends, which closes the job.
    job = _create_job(_KILL_ON_CLOSE)
    if not kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess()):
        raise ctypes.WinError(ctypes.get_last_error())
