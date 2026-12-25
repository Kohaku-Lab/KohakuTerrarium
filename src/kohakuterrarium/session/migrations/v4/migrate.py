"""The two ways into format 4: from v2 and from v3."""

from collections import Counter
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.core.conversation.file_note import UNREADABLE
from kohakuterrarium.session.files import version_in_name
from kohakuterrarium.session.repair.note import add_file_note
from kohakuterrarium.session.migrations.v4.branch_paths import convert_events
from kohakuterrarium.session.migrations.v4.conversations import cut_conversations
from kohakuterrarium.session.migrations.v4.copying import migrate_copy
from kohakuterrarium.session.repair.mark import SOURCE_KEY, source_record
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.path_codec import NODE_FORMAT_VERSION
from kohakuterrarium.session.store.lifecycle.version import archive_family
from kohakuterrarium.session.store.records.conversation.snapshot import is_records_key
from kohakuterrarium.session.vault.io import key_text, read_values, scan_keys
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

TARGET_VERSION = 4
_SMALL_TABLES = ("meta", "state", "channels", "subagents", "jobs")


def migrate_v2(source_path: str, target_path: str) -> None:
    """Produce a v4 session at ``target_path`` from the v2 ``source_path``."""
    _migrate(source_path, target_path, 2)


def migrate_v3(source_path: str, target_path: str) -> None:
    """Produce a v4 session at ``target_path`` from the v3 ``source_path``."""
    _migrate(source_path, target_path, 3)


def convert_copy(source: Path, building: Path, version: int) -> None:
    """Bring ``building``, a copy of the v2 or v3 session ``source``, to format 4."""
    source_path = str(source)
    lineage = {
        "migrated_from": source_path,
        "source_version": version,
        "migrated_at": datetime.now(timezone.utc).isoformat(),
        "migrator": f"v{version}_to_v{TARGET_VERSION}",
    }

    store = SessionStore(str(building))
    try:
        records = {source.name: source_record(source, store.event_ends())}
        records |= _other_files(source)
        lost = convert_events(store, rewrite=version < NODE_FORMAT_VERSION)
        others = _drop_damaged_rows(store)
        _note(store, lost, cut_conversations(store), others, source_path)
        _record(store, lineage)
        store.meta[SOURCE_KEY] = records
        # The last write: until it, the copy reads as its source's format.
        store.meta["format_version"] = TARGET_VERSION
        store.flush()
    finally:
        store.close(update_status=False)


def _other_files(source: Path) -> dict[str, dict]:
    """The records of the files of the session that are older than ``source``."""
    records = {}
    for version, path in archive_family(source):
        if path.name == source.name or (version or 0) > version_in_name(source):
            continue
        try:
            older = SessionStore.open_readonly(path)
        except Exception as exc:
            logger.warning(
                "Older session file unreadable", path=str(path), error=str(exc)
            )
            continue
        try:
            records[path.name] = source_record(path, older.event_ends())
        finally:
            older.close(update_status=False)
    return records


def _migrate(source_path: str, target_path: str, version: int) -> None:
    source = Path(source_path)
    rewrite = partial(convert_copy, source, version=version)
    migrate_copy(source, Path(target_path), rewrite)
    logger.info(
        "Migrated session",
        source=source_path,
        destination=target_path,
        source_version=version,
    )


def _drop_damaged_rows(store: SessionStore) -> int:
    """Take the damaged rows of the smaller tables out of a copy; return how many."""
    count = 0
    for name in _SMALL_TABLES:
        damaged: list[Any] = []
        table = getattr(store, name)
        keys = [key for key in scan_keys(table) if not is_records_key(key_text(key))]
        for _ in read_values(table, keys, what=name, unreadable=damaged):
            pass
        for key in damaged:
            table.delete(key)
        count += len(damaged)
    return count


def _note(
    store: SessionStore,
    lost: Counter[str],
    changed: list[str],
    others: int,
    source: str,
) -> None:
    """Say in the chat of each creature what of it did not come over."""
    if others:
        add_file_note(store, UNREADABLE, file=source, others=others)
    for agent in dict.fromkeys([*lost, *changed]):
        add_file_note(
            store,
            UNREADABLE,
            agent=agent,
            file=source,
            entries=lost[agent],
            conversation=agent in changed,
        )


def _record(store: SessionStore, lineage: dict) -> None:
    store.meta["migrated_from"] = lineage
    recorded = store.meta.get("lineage")
    merged = dict(recorded) if isinstance(recorded, dict) else {}
    earlier = merged.get("migration")
    merged["migration"] = {**lineage, "previous": earlier} if earlier else lineage
    store.meta["lineage"] = merged
