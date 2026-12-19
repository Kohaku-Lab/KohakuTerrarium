"""Migrate a v2 session to v3: branch paths stored once as lineage nodes.

The destination is a whole-file copy, so every table the source carries
arrives with it; only the event rows are rewritten (blocking I/O).
"""

import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from kohakuterrarium.session.occupancy.gate import acquire_legacy
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.vault.io import READ_CHUNK, read_values, scan_keys
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

TARGET_VERSION = 3


def _copy_file(source: Path, target: Path) -> None:
    """Copy ``source`` through SQLite's backup, write-ahead data included."""
    live = live_store_for(source)
    if live is not None:
        live.flush()
    lease = acquire_legacy(source, "migration_source_copy")
    released = False
    try:
        with closing(
            sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
        ) as reader:
            with closing(sqlite3.connect(target)) as writer:
                reader.backup(writer)
        released = True
    finally:
        lease.finish(source_released=released)


def _rewrite_events(target: Path, lineage: dict) -> int:
    """Write every event row back through the v3 store; return how many."""
    store = SessionStore(str(target))
    try:
        # Stamped before the first write, which is what turns node storage on.
        store.meta["format_version"] = TARGET_VERSION
        keys = scan_keys(store.events)
        for start in range(0, len(keys), READ_CHUNK):
            chunk = keys[start : start + READ_CHUNK]
            rows = list(read_values(store.events, chunk, what="event", strict=True))
            if len(rows) != len(chunk):
                raise ValueError("event rows changed during migration")
            store.events.put_many(rows)
        store.meta["migrated_from"] = lineage
        recorded = store.meta.get("lineage")
        merged = dict(recorded) if isinstance(recorded, dict) else {}
        earlier = merged.get("migration")
        merged["migration"] = {**lineage, "previous": earlier} if earlier else lineage
        store.meta["lineage"] = merged
        store.flush()
        return len(keys)
    finally:
        store.close(update_status=False)


def _reclaim(target: Path) -> None:
    """Return the space the rewritten rows freed; the copy is valid without it."""
    lease = acquire_legacy(target, "migration_vacuum")
    released = False
    try:
        with closing(sqlite3.connect(target)) as db:
            try:
                db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                db.execute("VACUUM")
            except sqlite3.Error as exc:
                logger.warning(
                    "Migrated session was not compacted",
                    path=str(target),
                    error=str(exc),
                )
        released = True
    finally:
        lease.finish(source_released=released)


def migrate(source_path: str, target_path: str) -> None:
    """Produce a v3 session at ``target_path`` from the v2 ``source_path``."""
    source = Path(source_path)
    target = Path(target_path)
    if not source.exists():
        raise FileNotFoundError(source)
    if target.exists():
        raise FileExistsError(target)

    _copy_file(source, target)
    lineage = {
        "migrated_from": str(source),
        "source_version": 2,
        "migrated_at": datetime.now(timezone.utc).isoformat(),
        "migrator": "v2_to_v3",
    }
    events = _rewrite_events(target, lineage)
    _reclaim(target)
    logger.info(
        "Migrated session branch paths",
        source=str(source),
        destination=str(target),
        events=events,
    )
