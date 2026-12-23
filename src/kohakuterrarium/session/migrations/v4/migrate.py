"""The two ways into format 4: from v2 and from v3."""

from datetime import datetime, timezone
from pathlib import Path

from kohakuterrarium.session.migrations.v4.branch_paths import rewrite_branch_paths
from kohakuterrarium.session.migrations.v4.conversations import cut_conversations
from kohakuterrarium.session.migrations.v4.copying import migrate_copy
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.path_codec import NODE_FORMAT_VERSION
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

TARGET_VERSION = 4


def migrate_v2(source_path: str, target_path: str) -> None:
    """Produce a v4 session at ``target_path`` from the v2 ``source_path``."""
    _migrate(source_path, target_path, 2)


def migrate_v3(source_path: str, target_path: str) -> None:
    """Produce a v4 session at ``target_path`` from the v3 ``source_path``."""
    _migrate(source_path, target_path, 3)


def _migrate(source_path: str, target_path: str, version: int) -> None:
    lineage = {
        "migrated_from": source_path,
        "source_version": version,
        "migrated_at": datetime.now(timezone.utc).isoformat(),
        "migrator": f"v{version}_to_v{TARGET_VERSION}",
    }

    def rewrite(building: Path) -> int:
        store = SessionStore(str(building))
        try:
            freed = 0
            if version < NODE_FORMAT_VERSION:
                freed = rewrite_branch_paths(store)
            cut_conversations(store)
            _record(store, lineage)
            # The last write: until it, the copy reads as its source's format.
            store.meta["format_version"] = TARGET_VERSION
            store.flush()
            return freed
        finally:
            store.close(update_status=False)

    migrate_copy(Path(source_path), Path(target_path), rewrite)
    logger.info(
        "Migrated session",
        source=source_path,
        destination=target_path,
        source_version=version,
    )


def _record(store: SessionStore, lineage: dict) -> None:
    store.meta["migrated_from"] = lineage
    recorded = store.meta.get("lineage")
    merged = dict(recorded) if isinstance(recorded, dict) else {}
    earlier = merged.get("migration")
    merged["migration"] = {**lineage, "previous": earlier} if earlier else lineage
    store.meta["lineage"] = merged
