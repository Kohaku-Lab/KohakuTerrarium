"""The program of the agent that runs the command, and the one that runs this."""

import ctypes
import json
import os
import subprocess
from pathlib import Path
from typing import Any

from kohakuterrarium.link.client.texts import in_codex

# Environment variables that name the session of the agent that runs the command.
_AGENT_SESSIONS = ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID")
# The process of the agent's program, for a command that runs beside it.
BESIDE = "KT_LINK_BESIDE"


def agent_session() -> str:
    return next((os.environ[n] for n in _AGENT_SESSIONS if os.environ.get(n)), "")


def claude_folder() -> Path | None:
    """The folder in which the Claude Code around this command was started, where it says so.

    From there it takes its settings, whatever folder its commands run in.
    """
    kept = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    file = kept / "sessions" / f"{os.environ.get('CLAUDE_PID', '')}.json"
    try:
        session = json.loads(file.read_text(encoding="utf-8"))
        # An earlier program had the same number.
        if session["sessionId"] != os.environ.get("CLAUDE_CODE_SESSION_ID"):
            return None
        return Path(session["cwd"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


class _ProcessEntry(ctypes.Structure):
    """``PROCESSENTRY32W`` of Windows."""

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


def _windows() -> Any:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    kernel.OpenProcess.restype = ctypes.c_void_p
    return kernel


def _processes() -> dict[int, tuple[int, str]]:
    """Every process with its parent and its name."""
    if os.name != "nt":
        command = ["ps", "-A", "-o", "pid=,ppid=,comm="]
        listed = subprocess.run(command, capture_output=True, text=True).stdout
        rows = [line.split(None, 2) for line in listed.splitlines()]
        return {int(r[0]): (int(r[1]), Path(r[2]).name) for r in rows if len(r) == 3}
    kernel, entry, found = _windows(), _ProcessEntry(), {}
    entry.size = ctypes.sizeof(entry)
    snapshot = ctypes.c_void_p(kernel.CreateToolhelp32Snapshot(0x2, 0))
    more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
    while more:
        found[entry.pid] = (entry.parent, entry.name)
        more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    kernel.CloseHandle(snapshot)
    return found


def ancestor(name: str) -> int:
    """The nearest process above this one that is called ``name``..., else 0."""
    try:
        known = _processes()
    except (OSError, ValueError):
        return 0
    pid, met = os.getpid(), set()
    while pid in known and pid not in met:
        met.add(pid)
        pid = known[pid][0]
        if pid in known and known[pid][1].lower().startswith(name):
            return pid
    return 0


def runs(pid: int) -> bool:
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True
    kernel = _windows()
    process = ctypes.c_void_p(kernel.OpenProcess(0x100000, False, pid))
    if not process:
        # 5: it is there, and somebody else's.
        return ctypes.get_last_error() == 5
    still = kernel.WaitForSingleObject(process, 0) == 0x102
    kernel.CloseHandle(process)
    return still


def agent_process() -> int:
    """The process of the program that this command works for, 0 when it is not known."""
    known = os.environ.get(BESIDE, "")
    if not known and not in_codex():
        known = os.environ.get("CLAUDE_PID", "")
    return int(known) if known.isdigit() else ancestor("codex")


def still_there(process: int) -> bool:
    return not process or runs(process)


def itself() -> str:
    """The file that runs this program: this one, where all of it is one file."""
    file = Path(__file__)
    return os.path.abspath(file.with_name("__main__.py") if __package__ else file)
