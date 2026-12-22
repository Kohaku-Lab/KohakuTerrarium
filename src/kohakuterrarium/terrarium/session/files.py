"""File names and removal of the session files the engine creates itself."""

import shutil
from pathlib import Path

# Session listings do not match this suffix, and the artifact folder it gives
# (``<name>.kohakutr.copy.artifacts``) belongs to no session file.
PARTIAL_SUFFIX = ".copy.partial"


def partial_path(path: Path) -> Path:
    """Where the file is built before it gets its session name."""
    return path.with_name(path.name + PARTIAL_SUFFIX)


def artifacts_path(path: Path) -> Path:
    """The artifact folder of a session file, whether or not it exists."""
    return path.with_name(f"{path.stem}.artifacts")


def delete_store_files(path: Path) -> None:
    """Remove a closed session file with its sidecars and artifacts."""
    for suffix in ("", "-wal", "-shm", ".lock"):
        path.with_name(path.name + suffix).unlink(missing_ok=True)
    shutil.rmtree(artifacts_path(path), ignore_errors=True)
