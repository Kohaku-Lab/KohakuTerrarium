"""Explicit offline maintenance of the search index of a session."""

from __future__ import annotations

import re
import sqlite3
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from kohakuterrarium.core.conversation.continuation import load_persisted_branch_view
from kohakuterrarium.session.search.blocks import extract_blocks
from kohakuterrarium.session.search.embedding import (
    NullEmbedder,
    create_embedder,
)
from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.search.source_events import sourced_events
from kohakuterrarium.session.search.tables import keywords as keyword_table
from kohakuterrarium.session.search.tables.previous import release_vector_space
from kohakuterrarium.session.search.tables.vectors import TABLE as VECTORS
from kohakuterrarium.session.search.tables.vectors import VectorTable
from kohakuterrarium.session.occupancy.gate import acquire_legacy, resource_gate
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.lock import (
    acquire_writer_lock,
    release_writer_lock,
    unique_lock_authorities,
)
from kohakuterrarium.session.store.lifecycle.version import require_writable_format
from kohakuterrarium.session.vault.read import (
    is_snapshot_target,
    open_read_table_or_absent,
)
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Tables with one row per indexed text, of the current and the former index.
_TEXT_TABLES = ("history_blocks_values", "memory_fts_values")
_VECTOR_TABLE = re.compile(r"memory_vec_(\d+)d\Z")


class RebuildRefused(ValueError):
    """A rebuild needs an explicit choice or a safe, stopped Session."""


@dataclass(frozen=True)
class IndexInventory:
    fts_rows: int
    vector_rows: tuple[tuple[int, int], ...]
    database_bytes: int

    @property
    def vectors_present(self) -> bool:
        return any(rows for _, rows in self.vector_rows)


@dataclass(frozen=True)
class RebuildResult:
    agents: tuple[str, ...]
    events: int
    fts_rows: int
    vector_rows: int
    vector_policy: str
    backup: Path


@contextmanager
def _offline_database(path: Path):
    """Read inventory or make a backup with no concurrent native handles."""
    if live_store_for(path) is not None:
        raise RebuildRefused("Session is currently open; close it before rebuilding.")
    admission = resource_gate.try_fast(path, eligible=True)
    if admission.lease is None:
        raise RebuildRefused(
            f"Session has active or uncertain native occupancy ({admission.reason}); "
            "close Store and index handles before rebuilding."
        )
    db = None
    released = False
    try:
        source = path.resolve(strict=True)
        mode = "immutable=1" if is_snapshot_target(source, True) else "mode=ro"
        db = sqlite3.connect(source.as_uri() + "?" + mode, uri=True, timeout=0)
        yield db
    finally:
        try:
            if db is not None:
                db.close()
            released = True
        finally:
            admission.lease.finish(source_released=released)


def _inventory(db, source: Path) -> IndexInventory:
    names = {name for (name,) in db.execute("SELECT name FROM sqlite_master")}
    fts_rows = sum(
        int(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        for table in _TEXT_TABLES
        if table in names
    )
    vectors: dict[int, int] = {}
    for name in sorted(names):
        found = _VECTOR_TABLE.fullmatch(name)
        if not found:
            continue
        shadow = name + "_rowids"
        if shadow not in names:
            raise RebuildRefused(f"Cannot account for vector table {name!r}.")
        count = int(db.execute(f'SELECT COUNT(*) FROM "{shadow}"').fetchone()[0])
        vectors[int(found.group(1))] = count
    with closing(open_read_table_or_absent(source, VECTORS, snapshot=True)) as table:
        for space in VectorTable(table).spaces():
            size = space["dimensions"]
            vectors[size] = vectors.get(size, 0) + space["vectors"]
    return IndexInventory(
        fts_rows, tuple(sorted(vectors.items())), source.stat().st_size
    )


def inspect_index(path: Path) -> IndexInventory:
    """Inspect existing index counts without opening writable Vaults."""
    source = coerce_fs_path(path)
    with _offline_database(source) as db:
        return _inventory(db, source)


def _backup(db, source: Path) -> Path:
    """Create and validate a logical SQLite backup, including committed WAL data."""
    path = source.with_name(
        f"{source.name}.before-index-rebuild-{uuid4().hex[:12]}.bak"
    )
    try:
        with closing(sqlite3.connect(path)) as writer:
            db.backup(writer)
            if writer.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise RebuildRefused("Backup verification failed.")
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path


def _source_agents(store, history: HistoryIndex) -> tuple[str, ...]:
    names = {
        name
        for name in store.load_meta().get("agents", ())
        if isinstance(name, str) and name
    }
    physical = set()
    for key in store._event_key_names():
        prefix, sep, suffix = key.rpartition(":e")
        if sep and prefix and suffix.isascii() and suffix.isdecimal():
            physical.add(prefix)

    known = physical.union(*store.joined.later_names().values())
    for name in history.indexed_agents():
        if name not in known:
            raise RebuildRefused(
                f"Indexed Agent {name!r} has no physical source events; "
                "refusing to replace its Search index."
            )
    return tuple(sorted(names | physical))


def _check_events(store, names) -> int:
    """Prove that every event can be read and indexed; how many there are."""
    count = 0
    for name in names:
        try:
            rows = sourced_events(store, name, strict=True)
            extract_blocks(name, rows)
            load_persisted_branch_view(store, name)
        except Exception as exc:
            raise RebuildRefused(
                f"Cannot read or project source events for {name!r}: {exc}"
            ) from exc
        count += len(rows)
    return count


def _resolve_embedder(store, provider, model, dimensions):
    saved = store.state.get("embedding_config")
    config = dict(saved) if isinstance(saved, dict) else {}
    for key, value in (
        ("provider", provider),
        ("model", model),
        ("dimensions", dimensions),
    ):
        if value is not None:
            config[key] = value
    if not config.get("provider") or config["provider"] == "none":
        raise RebuildRefused("Provide an embedding provider for vector rebuild.")
    return create_embedder(config), config


def _rebuild_indexes(store, history, names, policy, embedder, config):
    """Index every agent from its first event; ``(text rows, vector rows)``."""
    if policy == "rebuild":
        history.attach_embedder(embedder)
        store.state["embedding_config"] = config
    elif policy == "drop":
        store.state["embedding_config"] = {"provider": "none"}
    history.clear()
    for name in names:
        history.update(name)
    stats = history.get_stats()
    return stats["fts_blocks"], stats["vec_blocks"]


def _merge_words(db: sqlite3.Connection, table: str) -> None:
    """Merge a keyword table's word lists, which drops those of deleted rows."""
    try:
        db.execute(f"INSERT INTO {table}({table}) VALUES ('optimize')")
        db.commit()
    except sqlite3.OperationalError as exc:
        # The table is missing, or this Python has no full-text module.
        logger.debug("Word lists were not merged", table=table, error=str(exc))


def _compact(path: Path) -> None:
    """Give the space of the replaced index back; a failure keeps the file as is."""
    lease = acquire_legacy(path, "search_compact")
    released = False
    try:
        with closing(sqlite3.connect(path)) as db:
            release_vector_space(db)
            for table in ("memory_fts", keyword_table.TABLE):
                _merge_words(db, table)
            db.execute("VACUUM")
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        released = True
    except sqlite3.Error as exc:
        released = True
        logger.warning("Session was not compacted", path=str(path), error=str(exc))
    finally:
        lease.finish(source_released=released)


def rebuild_history_index(
    path: str | Path,
    *,
    vectors: str = "auto",
    provider: str | None = None,
    model: str | None = None,
    dimensions: int | None = None,
) -> RebuildResult:
    """Rebuild offline; keep the Session stopped until maintenance succeeds.

    Vector rebuilding uses the saved embedding configuration with explicit
    overrides, and persists the configuration used to construct the model.
    """
    source = coerce_fs_path(path)
    if not source.is_file():
        raise FileNotFoundError(source)
    if vectors not in {"auto", "drop", "rebuild"}:
        raise ValueError("vectors must be auto, drop, or rebuild")
    if vectors != "rebuild" and any(
        item is not None for item in (provider, model, dimensions)
    ):
        raise ValueError("Embedding settings require --vectors rebuild")

    actual = source.resolve(strict=True)
    guards = ExitStack()
    backup = None
    try:
        for authority in unique_lock_authorities([source, actual], ".lock"):
            guards.callback(release_writer_lock, acquire_writer_lock(authority))
        # The same admission used by Store opens, before creating a backup.
        require_writable_format(source)
        with _offline_database(source) as db:
            inventory = _inventory(db, source)
            if vectors == "auto" and inventory.vectors_present:
                raise RebuildRefused(
                    "Existing vectors require --vectors rebuild (may incur model/API "
                    "cost) or --vectors drop (disable semantic search)."
                )
            backup = _backup(db, source)

        policy = "fts" if vectors == "auto" else vectors
        with ExitStack() as stack:
            store = SessionStore(actual)
            stack.callback(store.close, update_status=False)
            history = HistoryIndex(store.path, store=store)
            stack.callback(history.close)
            names = _source_agents(store, history)
            events = _check_events(store, names)
            embedder = config = None
            if policy == "rebuild":
                embedder, config = _resolve_embedder(store, provider, model, dimensions)
                if isinstance(embedder, NullEmbedder) or embedder.dimensions <= 0:
                    raise RebuildRefused("Vector rebuild needs a real embedding model.")
            fts, vec = _rebuild_indexes(store, history, names, policy, embedder, config)
        _compact(actual)
        return RebuildResult(names, events, fts, vec, policy, backup)
    except Exception as exc:
        if backup is None:
            raise
        raise RebuildRefused(
            f"{exc} (original database backup: {backup}). "
            "If index updates started, the search index and the embedding configuration "
            "may be inconsistent. Keep the Session offline until a rebuild "
            "succeeds or the backup is restored."
        ) from exc
    finally:
        guards.close()
