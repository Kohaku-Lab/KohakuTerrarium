"""Build a migrated session beside its source and place it when it is complete."""

import os
import shutil
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, closing, contextmanager
from hashlib import blake2b
from pathlib import Path
from uuid import uuid4

from kohakuterrarium.session.migrations.artifacts import copy_artifacts
from kohakuterrarium.session.occupancy.gate import acquire_legacy
from kohakuterrarium.session.occupancy.registry import (
    close_beside,
    live_store_for,
)
from kohakuterrarium.session.repair.check import is_corruption
from kohakuterrarium.session.vault.pages import PAGE_SIZE
from kohakuterrarium.utils.drive_migration_lock import drive_sidecar_path
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import report_progress

logger = get_logger(__name__)

# Not a session file name, so listings and indexes skip a copy in progress.
BUILDING_SUFFIX = ".migrating"
# Tables of a former format that nothing reads any more.
UNUSED_TABLES = ("fts", "fts_values")
# A copy in progress untouched for this long belongs to a migration that died.
ABANDONED_SECONDS = 6 * 3600
# How often a source that is written to meanwhile is copied before that is accepted.
COPIES = 3


def migrate_copy(source: Path, target: Path, rewrite: Callable[[Path], None]) -> None:
    """Place a copy of ``source``, changed by ``rewrite``, at ``target``.

    The copy is built under a name no session listing recognizes, with every
    table of the source, and the Drives and artifacts beside it. ``rewrite``
    changes the copy, which is then packed into pages of the present size. A
    failure leaves the source as it was and no session at ``target``. A source
    that a store without the writer lock changes meanwhile is copied again.
    The caller holds the source, so nothing else builds this ``target``.
    """
    if not source.exists():
        raise FileNotFoundError(source)
    if target.exists():
        raise FileExistsError(target)

    discard_abandoned(target)
    building = building_name(target)
    packed = Path(f"{building}.packed")
    with ExitStack() as cleanup:
        cleanup.callback(discard, Path(drive_sidecar_path(building)))
        cleanup.callback(discard, building)
        cleanup.callback(discard, packed)
        for attempt in range(1, COPIES + 1):
            with _watched(source) as changed:
                report_progress("copying")
                copy_database(source, building)
                rewrite(building)
                report_progress("compacting")
                _seal(building, packed)
                if not changed():
                    break
            logger.info("Session changed while it was migrated", attempt=attempt)
            if attempt < COPIES:
                discard(packed)
                discard(building)
        drives = copy_drives(source, building)
        copy_artifacts(source, target, Path(f"{building}.artifacts"))
        if target.exists():
            raise FileExistsError(target)
        # The session comes last: without it, a copy of its Drives is replaced.
        if drives is not None:
            place(drives, Path(drive_sidecar_path(target)))
        place(packed if packed.exists() else building, target)


def _mark(target: Path) -> str:
    """The part of a building file's name that says what it will become."""
    return blake2b(target.name.encode(), digest_size=8).hexdigest()


def building_name(target: Path) -> Path:
    """A new name for a file that will become ``target``; no listing shows it."""
    return target.with_name(f".{_mark(target)}-{uuid4().hex}{BUILDING_SUFFIX}")


def is_being_built(target: Path) -> bool:
    """Whether a copy that will be ``target`` lies beside it, unfinished."""
    return any(target.parent.glob(f".{_mark(target)}-*{BUILDING_SUFFIX}"))


@contextmanager
def reading(source: Path) -> Iterator[sqlite3.Connection]:
    """A connection that only reads ``source``, which a live store may have open."""
    uri = f"{source.resolve().as_uri()}?mode=ro"
    db = sqlite3.connect(uri, uri=True, check_same_thread=False)
    try:
        yield db
    finally:
        close_beside(source, db.close)


@contextmanager
def _watched(source: Path) -> Iterator[Callable[[], bool]]:
    """Tell whether anyone wrote to ``source`` since the block began."""
    with reading(source) as db:

        def version() -> int:
            return db.execute("PRAGMA data_version").fetchone()[0]

        before = version()
        yield lambda: version() != before


def copy_database(source: Path, target: Path) -> None:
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
    with reading(source) as reader, closing(sqlite3.connect(target)) as writer:
        reader.backup(writer)


def copy_drives(source: Path, building: Path) -> Path | None:
    """Copy the Drives beside ``source`` to beside ``building``, if it has any."""
    drives = Path(drive_sidecar_path(source))
    if not drives.exists():
        return None
    copy = Path(drive_sidecar_path(building))
    _backup(drives, copy)
    return copy


def place(copy: Path, target: Path) -> None:
    """Give a finished copy its final name, without another file's leftovers."""
    for leftover in (*_sidecars(copy), *_sidecars(target)):
        leftover.unlink(missing_ok=True)
    os.replace(copy, target)


def _seal(building: Path, packed: Path) -> None:
    """Write the finished copy to ``packed``, without free space or unused tables.

    A damaged copy fails the migration. One that cannot be packed for another reason
    is left as the one to use; its write-ahead data is folded in, or the migration
    fails, since the file alone would be incomplete.
    """
    lease = acquire_legacy(building, "migration_seal")
    released = False
    try:
        with closing(sqlite3.connect(building, isolation_level=None)) as db:
            try:
                for table in UNUSED_TABLES:
                    db.execute(f"DROP TABLE IF EXISTS {table}")
                db.execute(f"PRAGMA page_size = {PAGE_SIZE}")
                db.execute("VACUUM INTO ?", (str(packed),))
            except sqlite3.Error as exc:
                discard(packed)
                if is_corruption(exc):
                    raise
                logger.warning(
                    "Migrated session was not compacted",
                    path=str(building),
                    error=str(exc),
                )
                busy = db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
                if busy:
                    raise RuntimeError("migrated session still has write-ahead data")
        released = True
    finally:
        lease.finish(source_released=released)


def discard(path: Path) -> None:
    for leftover in (path, *_sidecars(path)):
        leftover.unlink(missing_ok=True)


def discard_abandoned(target: Path) -> None:
    """Remove what killed migrations left: of ``target`` all, of others the old.

    The caller holds what ``target`` is made from, so nothing else is making it.
    """
    mark = _mark(target)
    cutoff = time.time() - ABANDONED_SECONDS
    for leftover in target.parent.glob(f".*{BUILDING_SUFFIX}*"):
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
