"""Whether a recorded process id still names the process it was recorded for.

Systems give the id of an ended process to a new one, so an id alone never says
which process it is. An identity adds when the process was created, in the
system's own clock, and stays the same for as long as the process runs.
"""

import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import NamedTuple

# A record without an identity is written shortly after its process was created.
_RECORD_DELAY_SECONDS = 60.0
_CLOCK_SLACK_SECONDS = 2.0

_ERROR_INVALID_PARAMETER = 87
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_STILL_ACTIVE = 259
_FILETIME_UNIX_EPOCH = 116_444_736_000_000_000


class Match(Enum):
    """What a recorded process id names now."""

    GONE = "gone"
    SAME = "same"
    OTHER = "other"
    UNKNOWN = "unknown"

    @property
    def ended(self) -> bool:
        """Whether the recorded process is certainly not running any more."""
        return self in (Match.GONE, Match.OTHER)


class _Process(NamedTuple):
    """A running process; the fields are empty where the system does not tell."""

    identity: str | None = None
    created: float | None = None


def is_running(pid: int) -> bool:
    """Whether any process has this id now."""
    return _look(pid) is not None


def identity(pid: int) -> str | None:
    """What tells this process from every other that had or will have its id."""
    process = _look(pid)
    return process.identity if process else None


def created_at(pid: int) -> datetime | None:
    """When the process with this id was created."""
    process = _look(pid)
    if process is None or process.created is None:
        return None
    return datetime.fromtimestamp(process.created, timezone.utc)


def match(pid: int, recorded: str | None, recorded_at: datetime | None) -> Match:
    """Compare the process with this id now to the one that was recorded.

    ``recorded`` is its :func:`identity`. Without one, ``recorded_at`` decides:
    the time when the record was written, just after the process was created.
    """
    process = _look(pid)
    if process is None:
        return Match.GONE
    if recorded and process.identity:
        return Match.SAME if recorded == process.identity else Match.OTHER
    if recorded or recorded_at is None or process.created is None:
        return Match.UNKNOWN
    delay = recorded_at.timestamp() - process.created
    if delay < -_CLOCK_SLACK_SECONDS:
        return Match.OTHER
    return Match.SAME if delay <= _RECORD_DELAY_SECONDS else Match.UNKNOWN


def _look(pid: int) -> _Process | None:
    if pid <= 0:
        return None
    if sys.platform == "win32":
        return _look_windows(pid)
    if not _is_taken(pid):
        return None
    if sys.platform in ("linux", "android"):
        return _look_linux(pid)
    return _look_ps(pid)


def _is_taken(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, OverflowError):
        return False
    except OSError:
        return True
    return True


def _look_windows(pid: int) -> _Process | None:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        missing = ctypes.get_last_error() == _ERROR_INVALID_PARAMETER
        return None if missing else _Process()
    handle = wintypes.HANDLE(handle)
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return _Process()
        if code.value != _STILL_ACTIVE:
            return None
        times = [wintypes.FILETIME() for _ in range(4)]
        if not kernel32.GetProcessTimes(handle, *map(ctypes.byref, times)):
            return _Process()
    finally:
        kernel32.CloseHandle(handle)
    ticks = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
    return _Process(f"windows:{ticks}", (ticks - _FILETIME_UNIX_EPOCH) / 1e7)


def _look_linux(pid: int) -> _Process | None:
    try:
        stat = Path(f"/proc/{pid}/stat").read_bytes()
        # The program's name, in brackets, may itself hold spaces and brackets.
        fields = stat.rpartition(b")")[2].split()
        state, ticks = fields[0], int(fields[19])
    except (OSError, IndexError, ValueError):
        return _Process() if _is_taken(pid) else None
    if state in (b"Z", b"X"):
        return None
    # Android does not let an app read when the system started, but tells how long ago.
    booted = time.time() - time.clock_gettime(time.CLOCK_BOOTTIME)
    created = booted + ticks / os.sysconf("SC_CLK_TCK")
    try:
        boot = Path("/proc/sys/kernel/random/boot_id").read_text("utf-8").strip()
    except (OSError, ValueError):
        return _Process(created=created)
    return _Process(f"linux:{boot}:{ticks}", created)


def _look_ps(pid: int) -> _Process | None:
    """macOS and other systems without a readable ``/proc``."""
    try:
        listed = subprocess.run(
            ["/bin/ps", "-o", "stat=,lstart=", "-p", str(pid)],
            env={**os.environ, "LC_ALL": "C", "TZ": "UTC"},
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout.split(maxsplit=1)
        created = datetime.strptime(listed[1].strip(), "%a %b %d %H:%M:%S %Y")
    except (OSError, IndexError, ValueError, subprocess.SubprocessError):
        return _Process() if _is_taken(pid) else None
    if listed[0].startswith("Z"):
        return None
    seconds = created.replace(tzinfo=timezone.utc).timestamp()
    return _Process(f"ps:{seconds:.0f}", seconds)
