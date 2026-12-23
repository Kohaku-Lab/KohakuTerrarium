"""The process between KT and a tunnel program, so that no tunnel outlives KT.

It ends the program when the pipe from KT closes, which also happens when KT crashes.
On Windows the program also ends with this process, whatever ends it.
"""

import ctypes
import os
import sys
from ctypes import wintypes

from kohakuterrarium.utils.owned_child import run_owned

OWNER = "kohakuterrarium.serving.tunnel.owner"
# First argument for a program whose own children, such as a browser, stay.
ALONE = "--alone"

_KILL_ON_CLOSE = 0x2000
_EXTENDED_LIMITS = 9
# What a tunnel program may know of KT's environment, which can hold keys.
_PASSED = frozenset(
    {
        "ALL_PROXY",
        "APPDATA",
        "COMSPEC",
        "DBUS_SESSION_BUS_ADDRESS",
        "DISPLAY",
        "HOME",
        "HTTPS_PROXY",
        "HTTP_PROXY",
        "LANG",
        "LOCALAPPDATA",
        "NO_PROXY",
        "PATH",
        "PATHEXT",
        "PROGRAMDATA",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "SSL_CERT_DIR",
        "SSL_CERT_FILE",
        "SYSTEMROOT",
        "TEMP",
        "TMP",
        "TMPDIR",
        "USERPROFILE",
        "WAYLAND_DISPLAY",
        "WINDIR",
        "XAUTHORITY",
        "XDG_CURRENT_DESKTOP",
        "XDG_DATA_DIRS",
        "XDG_RUNTIME_DIR",
    }
)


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


def _join_own_job() -> None:
    """Put this process and its later children into a job that ends with this process."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = (
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    )
    kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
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


def passed_environment(env: dict[str, str]) -> dict[str, str]:
    """The part of KT's environment a tunnel program gets."""
    return {key: value for key, value in env.items() if key.upper() in _PASSED}


def main() -> int:
    """Run the command in ``argv`` until it ends or KT does."""
    command = sys.argv[1:]
    alone = command[:1] == [ALONE]
    command = command[1:] if alone else command
    if not command:
        return 2
    try:
        if os.name == "nt" and not alone:
            _join_own_job()
        return run_owned(
            command, sys.stdin.buffer, env=passed_environment(dict(os.environ))
        )
    except OSError as exc:
        sys.stderr.write(f"tunnel program not started: {exc.strerror or exc}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
