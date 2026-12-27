"""Keeps tests out of the operator's real configuration and login folders.

:func:`refuse_writes` stops a write of this process before it happens;
:func:`child_environment` keeps the processes it starts out of there. The
snapshots find what a child process or a native library wrote; they open no file.
"""

import ctypes
import os
from collections.abc import Mapping
from pathlib import Path

REAL_HOME = Path(os.environ.get("KT_TEST_REAL_HOME", Path.home()))
REAL_CONFIG_DIR = REAL_HOME / ".kohakuterrarium"
PROTECTED: tuple[Path, ...] = (
    REAL_CONFIG_DIR,
    REAL_HOME / ".codex",
    REAL_HOME / ".grok",
    REAL_HOME / ".local" / "share" / "opencode",
)
SIDECAR_SUFFIXES: tuple[str, ...] = ("-wal", "-shm", "-journal", ".migrate-lock")
RUNTIME_STATE_SUBDIRS: tuple[str, ...] = (
    "run",
    "logs",
    "sessions/mirror",
    "buds",
)

# A file's size and modification time; None for a session, which KT may write.
Stamp = tuple[int, int] | None


_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
# How many leading arguments of an audited event are paths that change.
_CHANGING_EVENTS = {
    "os.mkdir": 1,
    "os.rename": 2,
    "os.remove": 1,
    "os.rmdir": 1,
    "os.link": 2,
    "os.symlink": 2,
    "os.truncate": 1,
    "sqlite3.connect": 1,
}


def refuse_writes(event: str, args: tuple) -> None:
    """Audit hook: raise before anything under :data:`PROTECTED` changes."""
    if event == "open":
        path, _, flags = args
        paths = (path,) if (flags or 0) & _WRITE_FLAGS else ()
    else:
        paths = args[: _CHANGING_EVENTS.get(event, 0)]
    for path in paths:
        if isinstance(path, (str, bytes, os.PathLike)) and _protected(path):
            raise PermissionError(
                f"a test tried to change {os.fsdecode(path)!r} in the operator's "
                "real home; let the code follow KT_CONFIG_DIR or HOME"
            )


def child_environment(given: Mapping | None, own: Path) -> Mapping | None:
    """The environment for a child process: what the test gave, but a child that would
    find the operator's home gets the test's home and KT folder (else ``own``)."""
    env = os.environ if given is None else given
    home = env.get("USERPROFILE" if os.name == "nt" else "HOME")
    config = env.get("KT_CONFIG_DIR") or home and Path(home, ".kohakuterrarium")
    changed = {}
    if not home:
        for name in ("HOME", "USERPROFILE"):
            if name in os.environ:
                changed[name] = os.environ[name]
    if not config or _protected(config):
        mine = os.environ.get("KT_CONFIG_DIR")
        changed["KT_CONFIG_DIR"] = str(own) if not mine or _protected(mine) else mine
    return {**env, **changed} if changed else given


def _protected(path: str | bytes | os.PathLike) -> bool:
    text = os.path.normcase(os.path.abspath(os.fsdecode(path)))
    for root in PROTECTED:
        folder = os.path.normcase(str(root))
        if text == folder or text.startswith(folder + os.sep):
            return True
    return False


def is_runtime_state(path: Path) -> bool:
    try:
        relative = path.relative_to(REAL_CONFIG_DIR)
    except ValueError:
        return False
    parts = relative.parts
    if "__pycache__" in parts or any(part.endswith(".pyc") for part in parts):
        return True
    if path.name.endswith(SIDECAR_SUFFIXES):
        return True
    return any(
        parts[: len(sub.split("/"))] == tuple(sub.split("/"))
        for sub in RUNTIME_STATE_SUBDIRS
    )


def is_session_file(path: Path) -> bool:
    try:
        path.relative_to(REAL_CONFIG_DIR / "sessions")
    except ValueError:
        return False
    return True


def snapshot() -> dict[str, Stamp]:
    """Stamp every file of the real configuration directory, unread."""
    result: dict[str, Stamp] = {}
    folders = [str(REAL_CONFIG_DIR)]
    while folders:
        try:
            # A listing brings the stamps along; asking file by file is slow in a big folder.
            with os.scandir(folders.pop()) as listed:
                entries = list(listed)
        except OSError:
            continue
        for entry in entries:
            path = Path(entry.path)
            if is_runtime_state(path):
                continue
            try:
                if entry.is_dir(follow_symlinks=False) and not entry.is_junction():
                    folders.append(entry.path)
                    continue
                found = entry.stat()
            except OSError:
                continue
            stamp = (found.st_size, found.st_mtime_ns)
            result[entry.path] = None if is_session_file(path) else stamp
    return result


def find_leaks(before: dict[str, Stamp], after: dict[str, Stamp]) -> list[str]:
    """Files that are new, gone or written again since the baseline snapshot."""
    leaks = [f"NEW: {path}" for path in after if path not in before]
    leaks += [f"DELETED: {path}" for path in before if path not in after]
    leaks += [
        f"WRITTEN: {path}"
        for path, stamp in after.items()
        if path in before and before[path] != stamp
    ]
    return leaks


def pid_alive(pid: int) -> bool:
    """Report whether a pid is running, without signalling it."""
    if os.name == "nt":
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def running_daemon_pid(config_dir: Path | None = None) -> int | None:
    """Return the pid of a live KT web daemon, or None if none is running."""
    root = REAL_CONFIG_DIR if config_dir is None else config_dir
    try:
        pid = int((root / "run" / "web.pid").read_text().strip())
    except (OSError, ValueError):
        return None
    return pid if pid_alive(pid) else None
