"""File names and removal of the session files the engine creates itself."""

import re
import shutil
import time
from pathlib import Path

from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.session.drives.migration_lock import drive_migration_lock_path
from kohakuterrarium.terrarium.drive.store.migration import drive_sidecar_family
from kohakuterrarium.utils.file.atomic import remove_file
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.file.names import names_in
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Session listings do not match this suffix, and the artifact folder it gives
# (``<name>.kohakutr.copy.artifacts``) belongs to no session file.
PARTIAL_SUFFIX = ".copy.partial"

_SIDECARS = ("-wal", "-shm")
_BESIDE_A_COPY = (*_SIDECARS, re.escape(".lock"))

# A finished copy is unlocked for the moment it takes to rename it.
_RENAME_GRACE = 60.0


def partial_path(path: Path) -> Path:
    """Where the file is built before it gets its session name."""
    return path.with_name(path.name + PARTIAL_SUFFIX)


def delete_store_files(path: Path) -> None:
    """Remove a closed session file with its sidecars and artifacts.

    Another process may read it at this moment. Requires blocking.
    """
    _delete_data(path)
    remove_file(_lock_path(path))


def delete_unwanted_session(path: Path) -> None:
    """Remove a closed session that whoever made it does not want after all (blocking).

    Nobody else knows its name, so the lock of its Drives goes too.
    """
    delete_store_files(path)
    for sidecar in drive_sidecar_family(path):
        remove_file(Path(sidecar))
    remove_file(drive_migration_lock_path(path))


def sweep_partials(directory: Path) -> None:
    """Remove the unfinished copies a crash left in ``directory`` (blocking).

    Only names :func:`partial_path` gives are touched. A copy that is being
    written stays: its writer holds the lock, or has just closed it to rename.
    """
    copies = re.compile(
        rf"(.+\.kohakutr{re.escape(PARTIAL_SUFFIX)})({'|'.join(_BESIDE_A_COPY)})?"
    )
    found = {
        match[1] for name in names_in(directory) if (match := copies.fullmatch(name))
    }
    for partial in (directory / name for name in sorted(found)):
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
        remove_file(path.with_name(path.name + ending))
    shutil.rmtree(artifacts_folder(path), ignore_errors=True)
