"""File names and removal of the session files the engine creates itself."""

import shutil
import time
from pathlib import Path

from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Session listings do not match this suffix, and the artifact folder it gives
# (``<name>.kohakutr.copy.artifacts``) belongs to no session file.
PARTIAL_SUFFIX = ".copy.partial"

_SIDECARS = ("-wal", "-shm")

# A finished copy is unlocked for the moment it takes to rename it.
_RENAME_GRACE = 60.0


def partial_path(path: Path) -> Path:
    """Where the file is built before it gets its session name."""
    return path.with_name(path.name + PARTIAL_SUFFIX)


def artifacts_path(path: Path) -> Path:
    """The artifact folder of a session file, whether or not it exists."""
    return path.with_name(f"{path.stem}.artifacts")


def delete_store_files(path: Path) -> None:
    """Remove a closed session file with its sidecars and artifacts."""
    _delete_data(path)
    _lock_path(path).unlink(missing_ok=True)


def sweep_partials(directory: Path) -> None:
    """Remove the unfinished copies a crash left in ``directory`` (blocking).

    Only names :func:`partial_path` gives are touched. A copy that is being
    written stays: its writer holds the lock, or has just closed it to rename.
    """
    found = set()
    for ending in ("", *_SIDECARS, ".lock"):
        for path in directory.glob(f"*.kohakutr{PARTIAL_SUFFIX}{ending}"):
            found.add(path.with_name(path.name.removesuffix(ending)))
    for partial in sorted(found):
        try:
            _remove_stale(partial)
        except OSError:
            logger.warning(
                "Unfinished session copy was not removed",
                path=str(partial),
                exc_info=True,
            )


def _remove_stale(partial: Path) -> None:
    files = [partial.with_name(partial.name + end) for end in ("", *_SIDECARS, ".lock")]
    written = max((p.stat().st_mtime for p in files if p.exists()), default=None)
    if written is None or time.time() - written < _RENAME_GRACE:
        return
    try:
        with FileLock(_lock_path(partial)):
            _delete_data(partial)
    except FileLockBusy:
        return
    _lock_path(partial).unlink(missing_ok=True)
    logger.info("Unfinished session copy removed", path=str(partial))


def _lock_path(path: Path) -> Path:
    return path.with_name(path.name + ".lock")


def _delete_data(path: Path) -> None:
    for ending in ("", *_SIDECARS):
        path.with_name(path.name + ending).unlink(missing_ok=True)
    shutil.rmtree(artifacts_path(path), ignore_errors=True)
