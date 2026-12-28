"""The programs that run on this computer: which started which, and their names."""

import ctypes
import subprocess
import sys
from pathlib import Path, PurePath
from typing import NamedTuple

_LIST_SECONDS = 10
_SNAPSHOT_OF_PROCESSES = 0x2
_INVALID_HANDLE = ctypes.c_void_p(-1).value


class Program(NamedTuple):
    """One running program; ``name`` is its file, without folder and ending."""

    parent: int
    name: str


class _Entry(ctypes.Structure):
    _fields_ = [
        ("size", ctypes.c_uint32),
        ("usage", ctypes.c_uint32),
        ("pid", ctypes.c_uint32),
        ("heap", ctypes.c_size_t),
        ("module", ctypes.c_uint32),
        ("threads", ctypes.c_uint32),
        ("parent", ctypes.c_uint32),
        ("priority", ctypes.c_int32),
        ("flags", ctypes.c_uint32),
        ("name", ctypes.c_wchar * 260),
    ]


def running() -> dict[int, Program]:
    """Every program by its id, without those that have ended. Blocking.

    Raises ``OSError`` or ``subprocess.SubprocessError`` when the system lists none.
    """
    if sys.platform == "win32":
        return _on_windows()
    if sys.platform in ("linux", "android"):
        return _in_proc()
    return _in_ps()


def above(pid: int, programs: dict[int, Program]) -> list[int]:
    """The programs above ``pid``, the nearest first."""
    found: list[int] = []
    while (known := programs.get(pid)) is not None:
        pid = known.parent
        if pid in found or pid not in programs:
            break
        found.append(pid)
    return found


def _in_proc() -> dict[int, Program]:
    found = {}
    for place in Path("/proc").glob("[0-9]*/stat"):
        try:
            said = place.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        # The name stands in brackets and may have some itself.
        head, _, rest = said.rpartition(")")
        match rest.split():
            case [state, parent, *_] if state not in "ZX":
                name = head.partition("(")[2]
                found[int(place.parent.name)] = Program(int(parent), name)
    return found


def _in_ps() -> dict[int, Program]:
    command = ["/bin/ps", "-axo", "pid=,ppid=,state=,comm="]
    listed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=_LIST_SECONDS,
        check=True,
    ).stdout
    rows = [line.split(None, 3) for line in listed.splitlines()]
    return {
        int(row[0]): Program(int(row[1]), PurePath(row[3]).name)
        for row in rows
        if len(row) == 4 and not row[2].startswith("Z")
    }


def _on_windows() -> dict[int, Program]:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    snapshot = kernel.CreateToolhelp32Snapshot(_SNAPSHOT_OF_PROCESSES, 0)
    if snapshot == _INVALID_HANDLE:
        raise ctypes.WinError(ctypes.get_last_error())
    handle, entry, found = ctypes.c_void_p(snapshot), _Entry(), {}
    entry.size = ctypes.sizeof(entry)
    more = kernel.Process32FirstW(handle, ctypes.byref(entry))
    while more:
        found[entry.pid] = Program(entry.parent, PurePath(entry.name).stem)
        more = kernel.Process32NextW(handle, ctypes.byref(entry))
    kernel.CloseHandle(handle)
    return found


__all__ = ["Program", "above", "running"]
