"""Explicit offline maintenance of the search index of a session, beside its file."""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterator
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from kohakuterrarium.session.conversation.continuation import load_persisted_branch_view
from kohakuterrarium.session.migrations import ensure_latest_version
from kohakuterrarium.session.own.parts import may_search_with, vouch_search
from kohakuterrarium.session.search.beside import history_beside
from kohakuterrarium.session.search.blocks import extract_blocks
from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.search.index_files import (
    index_file,
    index_files,
    remove_index,
)
from kohakuterrarium.session.search.models.embedding import (
    NullEmbedder,
    create_embedder,
    model_beside,
)
from kohakuterrarium.session.search.source_events import sourced_events
from kohakuterrarium.session.search.spent import record_tokens
from kohakuterrarium.session.search.tables import keywords as keyword_table
from kohakuterrarium.session.search.tables.stored_vectors import TABLE as VECTORS
from kohakuterrarium.session.search.tables.vectors import VectorTable
from kohakuterrarium.session.occupancy.gate import occupied, resource_gate
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.discovery import is_beside
from kohakuterrarium.session.store.lifecycle.lock import (
    acquire_writer_lock,
    release_writer_lock,
    unique_lock_authorities,
)
from kohakuterrarium.session.store.lifecycle.version import (
    FORMAT_VERSION,
    detect_format_version,
    require_writable_format,
)
from kohakuterrarium.session.vault.apart.process import database_copy, run_apart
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
    # The session file to go on with; an older one it was converted from stays.
    path: Path
    converted_from: Path | None = None


@contextmanager
def _offline(path: Path) -> Iterator[None]:
    """Keep every handle of this process off the file, or refuse."""
    if live_store_for(path) is not None:
        raise RebuildRefused("Session is currently open; close it before rebuilding.")
    admission = resource_gate.try_fast(path, eligible=True)
    if admission.lease is None:
        raise RebuildRefused(
            f"Session has active or uncertain native occupancy ({admission.reason}); "
            "close Store and index handles before rebuilding."
        )
    try:
        yield
    finally:
        admission.lease.finish(source_released=True)


def _inventory(source: Path) -> IndexInventory:
    """What there is beside the session, and of a former index in its file."""
    beside = index_file(source)
    found = [_inventory_of(file) for file in (source, beside) if file.exists()]
    vectors: dict[int, int] = {}
    for size, rows in (row for one in found for row in one.vector_rows):
        vectors[size] = vectors.get(size, 0) + rows
    return IndexInventory(
        sum(one.fts_rows for one in found),
        tuple(sorted(vectors.items())),
        source.stat().st_size + sum(one.stat().st_size for one in index_files(source)),
    )


def _inventory_of(source: Path) -> IndexInventory:
    still = is_snapshot_target(source, True)
    [found] = run_apart("read", source, [("SELECT name FROM sqlite_master",)], still)
    names = {name for (name,) in found}
    texts = [table for table in _TEXT_TABLES if table in names]
    sizes = {}
    for name in sorted(names):
        if (match := _VECTOR_TABLE.fullmatch(name)) is None:
            continue
        sizes[int(match[1])] = shadow = name + "_rowids"
        if shadow not in names:
            raise RebuildRefused(f"Cannot account for vector table {name!r}.")
    counted = [*texts, *sizes.values()]
    queries = [(f'SELECT COUNT(*) FROM "{table}"',) for table in counted]
    counts = [rows[0][0] for rows in run_apart("read", source, queries, still)]
    vectors = dict(zip(sizes, counts[len(texts) :], strict=True))
    with closing(open_read_table_or_absent(source, VECTORS, snapshot=True)) as table:
        for space in VectorTable(table).spaces():
            size = space["dimensions"]
            vectors[size] = vectors.get(size, 0) + space["vectors"]
    return IndexInventory(
        sum(counts[: len(texts)]),
        tuple(sorted(vectors.items())),
        source.stat().st_size,
    )


def inspect_index(path: Path) -> IndexInventory:
    """Inspect existing index counts without opening writable Vaults."""
    source = coerce_fs_path(path)
    with _offline(source):
        return _inventory(source)


def _backup(source: Path, converted_from: Path | None) -> Path:
    """Create and validate a logical SQLite backup, including committed WAL data.

    The index beside the session is copied too, with ``.search`` at the end. For a
    session that was just converted, its older file is the backup.
    """
    path = source.with_name(
        f"{source.name}.before-index-rebuild-{uuid4().hex[:12]}.bak"
    )
    try:
        if converted_from is None:
            database_copy(source, path)
        if (beside := index_file(source)).exists():
            database_copy(beside, Path(f"{path}.search"))
    except sqlite3.DatabaseError as exc:
        path.unlink(missing_ok=True)
        raise RebuildRefused(f"No whole backup could be made: {exc}") from exc
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return converted_from or path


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
    return tuple(sorted(names | {n for n in physical if not is_beside(n)}))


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
    saved = model_beside(store)
    if saved is None:
        saved = store.state.get("embedding_config")
        if isinstance(saved, dict) and not may_search_with(store, saved):
            saved = None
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


def _rebuild_indexes(store, inside, names, policy, embedder, config):
    """Index every agent from its first event; ``(text rows, vector rows)``."""
    if policy != "fts":
        store.state["embedding_config"] = config or {"provider": "none"}
        vouch_search(store, config)
    inside.clear()
    remove_index(store.path)
    with closing(history_beside(store.path, store)) as history:
        history.clear()
        if embedder is not None:
            history.attach_embedder(embedder)
            history.remember_model(config)
        for name in names:
            history.update(name)
        stats = history.get_stats()
    return stats["fts_blocks"], stats["vec_blocks"]


def _compact(path: Path) -> None:
    """Give the space of the replaced index back; a failure keeps the file as is."""
    try:
        with occupied(path, "search_compact"):
            run_apart("compact", path, ("memory_fts", keyword_table.TABLE))
    except sqlite3.Error as exc:
        logger.warning("Session was not compacted", path=str(path), error=str(exc))


def _require_choice(inventory: IndexInventory, vectors: str) -> None:
    if vectors == "auto" and inventory.vectors_present:
        raise RebuildRefused(
            "Existing vectors require --vectors rebuild (may incur model/API "
            "cost) or --vectors drop (disable semantic search)."
        )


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
    A session of an older format is converted first and its file stays as it is.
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

    former = source
    require_writable_format(source)
    if detect_format_version(source) < FORMAT_VERSION:
        _require_choice(inspect_index(source), vectors)
        source = ensure_latest_version(source)
        if detect_format_version(source) < FORMAT_VERSION:
            raise RebuildRefused("Session is open; close it before rebuilding.")

    converted_from = None if former == source else former
    actual = source.resolve(strict=True)
    guards = ExitStack()
    backup = None
    try:
        for authority in unique_lock_authorities([source, actual], ".lock"):
            guards.callback(release_writer_lock, acquire_writer_lock(authority))
        # The same admission used by Store opens, before creating a backup.
        require_writable_format(source)
        with _offline(source):
            _require_choice(_inventory(source), vectors)
            backup = _backup(source, converted_from)

        policy = "fts" if vectors == "auto" else vectors
        with ExitStack() as stack:
            store = SessionStore(actual)
            stack.callback(store.close, update_status=False)
            inside = HistoryIndex(store.path, store=store)
            stack.callback(inside.close)
            names = _source_agents(store, inside)
            events = _check_events(store, names)
            embedder = config = None
            if policy == "rebuild":
                embedder, config = _resolve_embedder(store, provider, model, dimensions)
                if isinstance(embedder, NullEmbedder) or embedder.dimensions <= 0:
                    raise RebuildRefused("Vector rebuild needs a real embedding model.")
            fts, vec = _rebuild_indexes(store, inside, names, policy, embedder, config)
            record_tokens(store, names[0] if names else "", embedder)
        _compact(actual)
        return RebuildResult(
            names, events, fts, vec, policy, backup, source, converted_from
        )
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
