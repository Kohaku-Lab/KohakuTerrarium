"""Build a migrated session beside its source and place it when it is complete."""

import os
import shutil
import sqlite3
import time
from collections.abc import Callable
from contextlib import ExitStack, closing
from hashlib import blake2b
from pathlib import Path
from uuid import uuid4

from kohakuterrarium.session.migrations.artifacts import copy_artifacts
from kohakuterrarium.session.occupancy.gate import acquire_legacy
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.utils.drive_migration_lock import drive_sidecar_path
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import report_progress

logger = get_logger(__name__)

# Not a session file name, so listings and indexes skip a copy in progress.
BUILDING_SUFFIX = ".migrating"
# The copy is compacted when that frees at least one part in this many.
MIN_FREE_SHARE = 5
# A copy in progress untouched for this long belongs to a migration that died.
ABANDONED_SECONDS = 6 * 3600


def migrate_copy(source: Path, target: Path, rewrite: Callable[[Path], int]) -> None:
    """Place a copy of ``source``, changed by ``rewrite``, at ``target``.

    The copy is built under a name no session listing recognizes, with every
    table of the source, and the Drives and artifacts beside it. ``rewrite``
    changes the copy and returns roughly how many bytes that freed inside its
    rows. A failure leaves the source as it was and no session at ``target``.
    The caller holds the source, so nothing else builds this ``target``.
    """
    if not source.exists():
        raise FileNotFoundError(source)
    if target.exists():
        raise FileExistsError(target)

    mark = blake2b(target.name.encode(), digest_size=8).hexdigest()
    _discard_abandoned(target.parent, mark)
    building = target.with_name(f".{mark}-{uuid4().hex}{BUILDING_SUFFIX}")
    with ExitStack() as cleanup:
        cleanup.callback(_discard, Path(drive_sidecar_path(building)))
        cleanup.callback(_discard, building)
        report_progress("copying")
        _copy_file(source, building)
        freed = rewrite(building)
        report_progress("compacting")
        _seal(building, freed)
        drives = _copy_drives(source, building)
        copy_artifacts(source, target, Path(f"{building}.artifacts"))
        if target.exists():
            raise FileExistsError(target)
        # The session comes last: without it, a copy of its Drives is replaced.
        if drives is not None:
            _place(drives, Path(drive_sidecar_path(target)))
        _place(building, target)


def _copy_file(source: Path, target: Path) -> None:
    """Copy ``source`` through SQLite's backup, write-ahead data included."""
    live = live_store_for(source)
    if live is not None:
        live.flush()
    lease = acquire_legacy(source, "migration_source_copy")
    released = False
    try:
        _backup(source, target)
        released = True
    finally:
        lease.finish(source_released=released)


def _backup(source: Path, target: Path) -> None:
    with closing(
        sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
    ) as reader:
        with closing(sqlite3.connect(target)) as writer:
            reader.backup(writer)


def _copy_drives(source: Path, building: Path) -> Path | None:
    """Copy the Drives beside ``source`` to beside ``building``, if it has any."""
    drives = Path(drive_sidecar_path(source))
    if not drives.exists():
        return None
    copy = Path(drive_sidecar_path(building))
    _backup(drives, copy)
    return copy


def _place(copy: Path, target: Path) -> None:
    """Give a finished copy its final name, without another file's leftovers."""
    for leftover in (*_sidecars(copy), *_sidecars(target)):
        leftover.unlink(missing_ok=True)
    os.replace(copy, target)


def _seal(target: Path, freed: int) -> None:
    """Compact the copy when that pays and fold its write-ahead data into it.

    ``freed`` counts the bytes freed inside rows, beside whole free pages.
    Compaction is best-effort; a write-ahead log that cannot be folded in
    fails the migration, since the file alone would be incomplete.
    """
    lease = acquire_legacy(target, "migration_seal")
    released = False
    try:
        with closing(sqlite3.connect(target)) as db:
            try:
                # Compacting rewrites the whole file, so it must free a real share.
                pages, size = (
                    db.execute(f"PRAGMA {name}").fetchone()[0]
                    for name in ("freelist_count", "page_size")
                )
                freed += pages * size
                if freed * MIN_FREE_SHARE >= target.stat().st_size:
                    db.execute("VACUUM")
            except sqlite3.Error as exc:
                logger.warning(
                    "Migrated session was not compacted",
                    path=str(target),
                    error=str(exc),
                )
            busy = db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
            if busy:
                raise RuntimeError("migrated session still has write-ahead data")
        released = True
    finally:
        lease.finish(source_released=released)


def _discard(path: Path) -> None:
    for leftover in (path, *_sidecars(path)):
        leftover.unlink(missing_ok=True)


def _discard_abandoned(folder: Path, mark: str) -> None:
    """Remove what killed migrations left: of this target all, of others the old."""
    cutoff = time.time() - ABANDONED_SECONDS
    for leftover in folder.glob(f".*{BUILDING_SUFFIX}*"):
        try:
            own = leftover.name.startswith(f".{mark}-")
            if not own and leftover.stat().st_mtime >= cutoff:
                continue
            if leftover.is_dir():
                shutil.rmtree(leftover)
            else:
                leftover.unlink()
        except OSError:
            continue


def _sidecars(path: Path) -> list[Path]:
    return [Path(f"{path}{suffix}") for suffix in ("-wal", "-shm", "-journal")]
