"""The files beside a session on a worker, and how each kind gets into the host's copy.

A new kind needs a way into the copy, or a session that is resumed comes back without it.
"""

from pathlib import Path

WAY = {
    "": "its records and rows, by session/sync.py",
    ".drives": "row by row, by session/state_sync",
    ".artifacts": "file by file, by session/artifact_sync",
    ".lock": "only true of this machine",
    ".drives.migrate-lock": "only true of this machine",
    ".drives.split-intent.json": "a division that is under way on this machine",
}
# What SQLite keeps beside a database while it is open.
_OPEN = ("-wal", "-shm", "-journal")


def without_a_way(home: Path, session_id: str) -> set[str]:
    """The endings of files and folders of a session in ``home`` that nobody sends."""
    name = f"{session_id}.kohakutr"
    found = {path.name for path in home.rglob(f"{session_id}*")}
    endings = {one.removeprefix(name).removeprefix(session_id) for one in found}
    for end in _OPEN:
        endings = {ending.removesuffix(end) for ending in endings}
    return endings - WAY.keys()
