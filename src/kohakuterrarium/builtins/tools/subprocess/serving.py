"""Whether a command that runs only waits for connections, as an idle server does."""

import asyncio
import ctypes
import os
import subprocess
import sys
from collections import defaultdict
from collections.abc import Iterable

from kohakuterrarium.builtins.tools.subprocess.shell_utils import job_of, mark_of
from kohakuterrarium.utils.process.mark import marked
from kohakuterrarium.utils.process.running import Program, above, running

_IPV4, _IPV6 = 2, 23
# TCP_TABLE_OWNER_PID_ALL. Of its rows: how long, where the state is; the pid is last.
_ALL_WITH_PID = 5
_ROWS = {_IPV4: (24, 0), _IPV6: (56, 48)}
_TOO_SMALL = 122
_WINDOWS_STATES = {2: "listens", 5: "connected"}
_LINUX_STATES = {"0A": "listens", "01": "connected"}
_LSOF_STATES = {"LISTEN": "listens", "ESTABLISHED": "connected"}
# Programs that only pass on what a server writes, the console of Windows, and shells:
# what a shell runs is looked at itself, and in Git Bash nothing leads up to the shell.
_NO_WORK = frozenset(
    {"awk", "cat", "conhost", "findstr", "grep", "head", "sed", "tail", "tee"}
    | {"bash", "cmd", "dash", "sh", "zsh"}
)

# The states of the TCP sockets of each process that has some.
States = dict[int, set[str]]


def only_waits(process: asyncio.subprocess.Process) -> bool:
    """Whether what ``process`` started is a server that nobody is connected to.

    It is none while another program runs beside the one that listens, such as a test
    that has started the server. ``process`` comes from ``start_process_tree``. Blocking.
    """
    if process.returncode is not None:
        return False
    try:
        programs = running()
        ours = _started_by(process, programs)
        if sys.platform == "win32":
            states = _on_windows(ours)
        elif sys.platform.startswith("linux"):
            states = _on_linux(process.pid, ours)
        else:
            states = _elsewhere(ours)
    except (OSError, subprocess.SubprocessError):
        return False
    if set().union(*states.values()) != {"listens"}:
        return False
    return not _works_beside(states.keys(), ours, programs)


def _started_by(
    process: asyncio.subprocess.Process, programs: dict[int, Program]
) -> set[int]:
    """``process`` and all it started, also in sessions of their own."""
    if sys.platform == "win32":
        job = job_of(process)
        return job.processes() if job is not None else set()
    mark = mark_of(process)
    found = marked(mark) if mark is not None else set()
    return found | {pid for pid in programs if _session_of(pid) == process.pid}


def _works_beside(
    servers: Iterable[int], ours: set[int], programs: dict[int, Program]
) -> bool:
    """Whether one of ``ours`` is neither a server, nor what started one, nor a part of one."""
    servers = set(servers)
    starters = {pid for server in servers for pid in above(server, programs)}
    for pid in (ours & programs.keys()) - servers - starters:
        if programs[pid].name.lower() in _NO_WORK:
            continue
        over = servers & set(above(pid, programs))
        # A test that serves by itself starts its browser in another session.
        if not any(_session_of(server) == _session_of(pid) for server in over):
            return True
    return False


def _on_windows(pids: set[int]) -> States:
    found: States = defaultdict(set)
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
            pid = int.from_bytes(row[-4:], "little")
            code = int.from_bytes(row[state_at : state_at + 4], "little")
            if pid in pids and (state := _WINDOWS_STATES.get(code)):
                found[pid].add(state)
    return found


def _on_linux(leader: int, pids: set[int]) -> States:
    sockets: dict[str, str] = {}
    for name in ("tcp", "tcp6"):
        try:
            with open(f"/proc/{leader}/net/{name}", encoding="ascii") as file:
                rows = [line.split() for line in file.readlines()[1:]]
        except FileNotFoundError:
            continue
        for row in rows:
            if state := _LINUX_STATES.get(row[3]):
                sockets[f"socket:[{row[9]}]"] = state
    found = {
        pid: {sockets[file] for file in _open_files(pid) & sockets.keys()}
        for pid in pids
    }
    return {pid: states for pid, states in found.items() if states}


def _session_of(pid: int) -> int:
    if sys.platform == "win32":
        return 0
    try:
        return os.getsid(pid)
    except OSError:
        return 0


def _open_files(pid: int) -> set[str]:
    found: set[str] = set()
    try:
        for entry in os.scandir(f"/proc/{pid}/fd"):
            found.add(os.readlink(entry.path))
    except OSError:
        pass
    return found


def _elsewhere(pids: set[int]) -> States:
    """macOS and BSD: ask ``lsof``."""
    if not pids:
        return {}
    states = "-sTCP:" + ",".join(_LSOF_STATES)
    these = ",".join(map(str, sorted(pids)))
    asked = ("lsof", "-nP", "-a", "-p", these, "-iTCP", states, "-FpT")
    said = subprocess.run(asked, capture_output=True, text=True, timeout=10).stdout
    found: States = defaultdict(set)
    pid = 0
    for line in said.splitlines():
        if line.startswith("p"):
            pid = int(line[1:])
        elif state := _LSOF_STATES.get(line.removeprefix("TST=")):
            found[pid].add(state)
    return found


__all__ = ["only_waits"]
