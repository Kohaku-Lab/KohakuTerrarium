"""The end of a session file that whoever made it does not want after all (blocking)."""

import shutil
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.session.drives.migration_lock import (
    drive_migration_lock_path,
    drive_sidecar_path,
)
from kohakuterrarium.session.occupancy.registry import take_away
from kohakuterrarium.utils.file.atomic import patiently, remove_file
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_LOGS = ("-wal", "-shm")


def remove_session(path: str | Path, lock: FileLock | None = None) -> bool:
    """Delete the closed session at ``path`` with its files, its Drives and its locks.

    ``lock`` is its writer lock when the caller holds it; it is given back. Returns
    False, and everything stays, when somebody else has the session open to write.
    """
    if lock is None:
        lock = FileLock(f"{path}.lock")
        try:
            lock.acquire()
        except FileLockBusy:
            return False
    try:
        # Who writes to it without the lock is known in this process.
        gone = patiently(lambda: take_away(path, _family(path), _writes))
    except OSError as error:
        logger.warning("Session file not deleted", path=str(path), error=str(error))
        gone = False
    try:
        if gone:
            shutil.rmtree(artifacts_folder(Path(path)), ignore_errors=True)
            _remove_drives(path)
    except OSError as error:
        logger.warning("Drives not deleted", path=str(path), error=str(error))
    finally:
        if gone:
            lock.remove()
        else:
            lock.release()
    return gone


def end_failed_start(path: str | Path, lock: FileLock) -> None:
    """Give back the writer ``lock`` of a session that could not be made at ``path``; what
    is there of it goes, unless something was written."""
    gone = False
    try:
        found = Path(path)
        if not found.exists() or found.stat().st_size == 0:
            gone = take_away(path, [found], _writes)
    except OSError as error:
        logger.debug("Empty session file stays", path=str(path), error=str(error))
    if gone:
        lock.remove()
    else:
        lock.release()


def _family(path: str | Path) -> list[Path]:
    return [Path(f"{path}{ending}") for ending in ("", *_LOGS)]


def _writes(store: Any) -> bool:
    """Whether ``store`` may have rows in the file: no reader, and none that still waits
    for the writer lock."""
    waits = store.wants_writer_lock and not store.holds_writer_lock
    return not store.read_only and not waits


def _remove_drives(path: str | Path) -> None:
    lock = FileLock(drive_migration_lock_path(path))
    try:
        lock.acquire()
    except FileLockBusy:
        return
    try:
        for file in _family(drive_sidecar_path(path)):
            remove_file(file)
    finally:
        lock.remove()


__all__ = ["end_failed_start", "remove_session"]
