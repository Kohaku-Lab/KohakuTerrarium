"""Build a migrated session beside its source and place it when it is complete."""

import sqlite3
from collections.abc import Callable
from contextlib import ExitStack, closing
from pathlib import Path

from kohakuterrarium.session.building import (
    building_name,
    copy_artifacts,
    discard,
    discard_abandoned,
    place,
)
from kohakuterrarium.session.drives.migration_lock import drive_sidecar_path
from kohakuterrarium.session.occupancy.gate import acquire_legacy, occupied
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.vault.apart.process import (
    connect_private,
    database_copy,
    watched,
)
from kohakuterrarium.session.vault.apart.program import is_corruption
from kohakuterrarium.session.vault.pages import SESSION_PAGE_SIZE
from kohakuterrarium.session.vault.read import is_snapshot_target
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import report_progress

logger = get_logger(__name__)

# Tables that nothing reads any more, and the texts of a search index: that is beside
# the session now. Its vectors stay, for they may have cost money.
UNUSED_TABLES = ("fts", "fts_values", "memory_fts", "memory_fts_values")
# Unused too, except where vectors are found by them.
_TEXTS, _VECTORS = ("history_blocks", "history_blocks_values"), "history_vectors"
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
            with watched(source) as changed:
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


def copy_database(source: Path, target: Path, *, snapshot: bool = False) -> None:
    """Copy ``source`` with what a live store of this process has still in memory.

    A ``snapshot`` leaves no write-ahead files beside a source that has none.
    """
    live = live_store_for(source)
    if live is not None:
        live.flush()
    with occupied(source, "migration_source_copy"):
        database_copy(source, target, is_snapshot_target(source, snapshot))


def copy_drives(source: Path, building: Path) -> Path | None:
    """Copy the Drives beside ``source`` to beside ``building``, if it has any."""
    drives = Path(drive_sidecar_path(source))
    if not drives.exists():
        return None
    copy = Path(drive_sidecar_path(building))
    database_copy(drives, copy)
    return copy


def _unused_texts(db: sqlite3.Connection) -> tuple[str, ...]:
    """The texts of a search index that has no vectors."""
    named = "SELECT 1 FROM sqlite_master WHERE name = ?"
    if db.execute(named, (_VECTORS,)).fetchone():
        if db.execute(f"SELECT 1 FROM {_VECTORS} LIMIT 1").fetchone():
            return ()
    return _TEXTS


def _seal(building: Path, packed: Path) -> None:
    """Write the finished copy to ``packed``, without free space or unused tables.

    A damaged copy fails the migration. One that cannot be packed for another reason
    is left as the one to use; its write-ahead data is folded in, or the migration
    fails, since the file alone would be incomplete.
    """
    lease = acquire_legacy(building, "migration_seal")
    released = False
    try:
        with closing(connect_private(building, isolation_level=None)) as db:
            try:
                for table in (*UNUSED_TABLES, *_unused_texts(db)):
                    db.execute(f"DROP TABLE IF EXISTS {table}")
                db.execute(f"PRAGMA page_size = {SESSION_PAGE_SIZE}")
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
