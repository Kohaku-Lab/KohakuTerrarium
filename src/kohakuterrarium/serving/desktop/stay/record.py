"""The record of a ``kt app`` server, through which it and a window take turns.

Each side writes only when it is its turn: a server that waits is joined or told to end
by a window, a window that is open closes or ends its server.
"""

import os
import secrets
from pathlib import Path
from typing import Any

from kohakuterrarium import __version__
from kohakuterrarium.hosting.installs.version import get_git_info
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.atomic import read_json, remove_file, write_json
from kohakuterrarium.utils.process.identity import Match, identity, match

#: Written by the server: a window can load it, nobody has it open, it did not start.
READY, WAITING, ERROR = "ready", "waiting", "error"
#: Written by a window: it wants the server, it has closed, the server has to end.
JOINED, CLOSED, SHUTDOWN = "joined", "closed", "shutdown"


def records_folder() -> Path:
    """Where the servers of ``kt app`` keep their records; created when missing."""
    folder = config_dir() / "run" / "app"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def new_record() -> Path:
    """The path of a record for a server about to start."""
    return records_folder() / f"{secrets.token_hex(8)}.json"


def read_record(path: Path) -> dict[str, Any]:
    """The record at ``path``; empty when it is missing or cannot be read."""
    found = read_json(path)
    return found if isinstance(found, dict) else {}


def write_record(path: Path, record: dict[str, Any]) -> None:
    """Replace the record at ``path``; other users of the computer cannot read it."""
    write_json(path, record)


def running_code() -> str:
    """Names the KT this process runs: its version, its commit and where it lies."""
    commit = str(get_git_info().get("commit") or "")
    package = Path(__file__).resolve().parents[3]
    return " ".join(part for part in (__version__, commit, str(package)) if part)


def describe_server(port: int) -> dict[str, Any]:
    """Where the server that is this process can be found."""
    pid = os.getpid()
    return {"port": port, "pid": pid, "process": identity(pid)}


def find_server(record: dict[str, Any]) -> Match:
    """What the process id in a record names now."""
    pid = record.get("pid")
    if not isinstance(pid, int):
        return Match.UNKNOWN
    return match(pid, record.get("process"), None)


def server_records() -> list[tuple[Path, dict[str, Any]]]:
    """The records of the servers that run; those of ended servers are deleted."""
    found = []
    for path in sorted(records_folder().glob("*.json")):
        record = read_record(path)
        state = find_server(record)
        if state.ended:
            remove_file(path)
        elif state is Match.SAME:
            found.append((path, record))
    return found


__all__ = [
    "CLOSED",
    "ERROR",
    "JOINED",
    "READY",
    "SHUTDOWN",
    "WAITING",
    "describe_server",
    "find_server",
    "new_record",
    "read_record",
    "records_folder",
    "running_code",
    "server_records",
    "write_record",
]
