"""Whether a command that runs only waits for connections, as an idle server does."""

import asyncio
import ctypes
import os
import re
import subprocess
import sys

from kohakuterrarium.builtins.tools.subprocess.shell_utils import job_of

_IPV4, _IPV6 = 2, 23
# TCP_TABLE_OWNER_PID_ALL. Of its rows: how long, where the state is; the pid is last.
_ALL_WITH_PID = 5
_ROWS = {_IPV4: (24, 0), _IPV6: (56, 48)}
_TOO_SMALL = 122
_WINDOWS_STATES = {2: "listens", 5: "connected"}
_LINUX_STATES = {"0A": "listens", "01": "connected"}
_LSOF_STATES = {"LISTEN": "listens", "ESTABLISHED": "connected"}


def only_waits(process: asyncio.subprocess.Process) -> bool:
    """Whether what ``process`` started listens on a TCP port and has no connection.

    ``process`` comes from ``start_process_tree``. Blocking.
    """
    if process.returncode is not None:
        return False
    try:
        if sys.platform == "win32":
            job = job_of(process)
            found = _on_windows(job.processes()) if job is not None else set()
        elif sys.platform.startswith("linux"):
            found = _on_linux(process.pid)
        else:
            found = _elsewhere(process.pid)
    except (OSError, subprocess.SubprocessError):
        return False
    return found == {"listens"}


def _on_windows(pids: set[int]) -> set[str]:
    found: set[str] = set()
    table_of = ctypes.WinDLL("iphlpapi").GetExtendedTcpTable
    for family, (length, state_at) in _ROWS.items():
        size = ctypes.c_ulong(0)
        table = ctypes.create_string_buffer(0)
        code = _TOO_SMALL
        while code == _TOO_SMALL:
            table = ctypes.create_string_buffer(size.value)
            code = table_of(table, ctypes.byref(size), False, family, _ALL_WITH_PID, 0)
        if code:
            continue
        rows = int.from_bytes(table.raw[:4], "little")
        for start in range(4, 4 + length * rows, length):
            row = table.raw[start : start + length]
            if int.from_bytes(row[-4:], "little") in pids:
                state = int.from_bytes(row[state_at : state_at + 4], "little")
                found.add(_WINDOWS_STATES.get(state, ""))
    return found - {""}


def _on_linux(session: int) -> set[str]:
    sockets: dict[str, str] = {}
    for name in ("tcp", "tcp6"):
        try:
            with open(f"/proc/{session}/net/{name}", encoding="ascii") as file:
                rows = [line.split() for line in file.readlines()[1:]]
        except FileNotFoundError:
            continue
        for row in rows:
            if state := _LINUX_STATES.get(row[3]):
                sockets[f"socket:[{row[9]}]"] = state
    pids = [pid for pid in os.listdir("/proc") if pid.isdigit()]
    ours = [pid for pid in pids if _session_of(pid) == session]
    return {sockets[file] for pid in ours for file in _open_files(pid) & sockets.keys()}


def _session_of(pid: str) -> int:
    try:
        return os.getsid(int(pid))
    except OSError:
        return 0


def _open_files(pid: str) -> set[str]:
    found: set[str] = set()
    try:
        for entry in os.scandir(f"/proc/{pid}/fd"):
            found.add(os.readlink(entry.path))
    except OSError:
        pass
    return found


def _elsewhere(group: int) -> set[str]:
    """macOS and BSD: ask ``lsof`` about the process group of the command."""
    states = "-sTCP:" + ",".join(_LSOF_STATES)
    asked = ("lsof", "-nP", "-a", "-g", str(group), "-iTCP", states, "-FT")
    said = subprocess.run(asked, capture_output=True, text=True, timeout=10).stdout
    return {_LSOF_STATES[state] for state in re.findall(r"^TST=(\w+)", said, re.M)}


__all__ = ["only_waits"]
