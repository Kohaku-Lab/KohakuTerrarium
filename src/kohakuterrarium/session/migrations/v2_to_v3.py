"""Migrate a v2 session to v3: branch paths stored once as lineage nodes.

The destination is a whole-file copy, so every table the source carries
arrives with it; only the event rows are rewritten. The Drives beside the
source are copied too (blocking I/O).
"""

import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from kohakuterrarium.session.occupancy.gate import acquire_legacy
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.vault.io import read_values, scan_keys
from kohakuterrarium.utils.drive_migration_lock import drive_sidecar_path
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import report_progress

logger = get_logger(__name__)

TARGET_VERSION = 3
# Not a session file name, so listings and indexes skip a copy in progress.
BUILDING_SUFFIX = ".migrating"
# Rows are read a few at a time: one may carry megabytes of attachments.
REWRITE_CHUNK = 16
# Stored bytes one (turn, branch) pair of a path takes, roughly.
PAIR_BYTES = 4
# A row is rewritten when its path is at least one part in this many of it.
MIN_SAVING = 16
# The copy is compacted when the rewrite freed at least one part in this many.
MIN_FREE_SHARE = 5
PROGRESS_SECONDS = 5.0
# A copy in progress untouched for this long belongs to a migration that died.
ABANDONED_SECONDS = 6 * 3600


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


def _weight(value: Any, limit: int) -> int:
    """Approximate stored bytes of ``value``, counted no further than ``limit``."""
    total = 0
    pending = [value]
    while pending and total <= limit:
        item = pending.pop()
        if isinstance(item, (str, bytes, bytearray)):
            total += len(item)
        elif isinstance(item, dict):
            total += 8 * len(item)
            pending.extend(item.values())
        elif isinstance(item, (list, tuple)):
            total += len(item)
            pending.extend(item)
        else:
            total += 8
    return total


def _worth_rewriting(event: Any) -> bool:
    """Whether storing ``event``'s path as a node frees a real share of its row."""
    path = event.get("parent_branch_path") if isinstance(event, dict) else None
    if not isinstance(path, list):
        return False
    saved = PAIR_BYTES * len(path)
    rest = {key: item for key, item in event.items() if key != "parent_branch_path"}
    return _weight(rest, saved * MIN_SAVING) <= saved * MIN_SAVING


def _rewrite_events(target: Path, lineage: dict) -> tuple[int, int]:
    """Write event rows back through the v3 store.

    A row whose payload dwarfs its path is left as it is: v3 reads both forms.
    Returns how many rows were rewritten and roughly how many bytes that freed.
    """
    store = SessionStore(str(target))
    try:
        # Stamped before the first write, which is what turns node storage on.
        store.meta["format_version"] = TARGET_VERSION
        keys = scan_keys(store.events)
        rewritten = 0
        freed = 0
        reported = time.monotonic()
        for start in range(0, len(keys), REWRITE_CHUNK):
            chunk = keys[start : start + REWRITE_CHUNK]
            rows = list(read_values(store.events, chunk, what="event", strict=True))
            if len(rows) != len(chunk):
                raise ValueError("event rows changed during migration")
            rows = [row for row in rows if _worth_rewriting(row[1])]
            store.events.put_many([(key, dict(event)) for key, event in rows])
            # Committed per batch, so rewritten rows never pile up in memory.
            store.events.flush_cache()
            rewritten += len(rows)
            freed += sum(PAIR_BYTES * len(row[1]["parent_branch_path"]) for row in rows)
            report_progress("migrating", start + len(chunk), len(keys))
            if time.monotonic() - reported >= PROGRESS_SECONDS:
                reported = time.monotonic()
                logger.info(
                    "Migrating session events",
                    done=start + len(chunk),
                    total=len(keys),
                    rewritten=rewritten,
                )
        store.meta["migrated_from"] = lineage
        recorded = store.meta.get("lineage")
        merged = dict(recorded) if isinstance(recorded, dict) else {}
        earlier = merged.get("migration")
        merged["migration"] = {**lineage, "previous": earlier} if earlier else lineage
        store.meta["lineage"] = merged
        store.flush()
        return rewritten, freed
    finally:
        store.close(update_status=False)


def _seal(target: Path, freed: int) -> None:
    """Compact the copy when that pays and fold its write-ahead data into it.

    Compaction is best-effort; a write-ahead log that cannot be folded in
    fails the migration, since the file alone would be incomplete.
    """
    lease = acquire_legacy(target, "migration_seal")
    released = False
    try:
        with closing(sqlite3.connect(target)) as db:
            try:
                # Compacting rewrites the whole file, so it must free a real share.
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


def _discard_abandoned(folder: Path) -> None:
    """Remove copies a killed migration left behind long ago."""
    cutoff = time.time() - ABANDONED_SECONDS
    for leftover in folder.glob(f".*{BUILDING_SUFFIX}*"):
        try:
            if leftover.stat().st_mtime < cutoff:
                leftover.unlink()
        except OSError:
            continue


def _sidecars(path: Path) -> tuple[Path, Path]:
    return Path(f"{path}-wal"), Path(f"{path}-shm")


def migrate(source_path: str, target_path: str) -> None:
    """Produce a v3 session at ``target_path`` from the v2 ``source_path``.

    The copy is built under a name no session listing recognizes and moved
    into place only once it is complete.
    """
    source = Path(source_path)
    target = Path(target_path)
    if not source.exists():
        raise FileNotFoundError(source)
    if target.exists():
        raise FileExistsError(target)

    _discard_abandoned(target.parent)
    building = target.with_name(f".{uuid4().hex}{BUILDING_SUFFIX}")
    lineage = {
        "migrated_from": str(source),
        "source_version": 2,
        "migrated_at": datetime.now(timezone.utc).isoformat(),
        "migrator": "v2_to_v3",
    }
    try:
        report_progress("copying")
        _copy_file(source, building)
        events, freed = _rewrite_events(building, lineage)
        report_progress("compacting")
        _seal(building, freed)
        drives = _copy_drives(source, building)
        if target.exists():
            raise FileExistsError(target)
        # The session comes last: without it, a copy of its Drives is replaced.
        if drives is not None:
            _place(drives, Path(drive_sidecar_path(target)))
        _place(building, target)
    except BaseException:
        _discard(building)
        _discard(Path(drive_sidecar_path(building)))
        raise
    logger.info(
        "Migrated session branch paths",
        source=str(source),
        destination=str(target),
        rewritten_events=events,
    )
