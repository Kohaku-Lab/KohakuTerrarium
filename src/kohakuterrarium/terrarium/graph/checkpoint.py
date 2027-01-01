"""Serialized graph-manifest checkpoint boundaries."""

import asyncio
import time
import weakref
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import (
    GraphManifestPersistenceError,
    SessionNotResumableError,
)

import kohakuterrarium.terrarium.graph.manifest as _manifest
import kohakuterrarium.terrarium.graph.snapshot as _topo_snap
from kohakuterrarium.core.config.secrets.given import given_at_once
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.graph.attendance import record_attendance
from kohakuterrarium.terrarium.session.observers import ObservingSessionStores
from kohakuterrarium.terrarium.session.successor import (
    publish_successors,
)
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from kohakuterrarium.terrarium.engine.engine import Terrarium


logger = get_logger(__name__)

_locks: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()
_dirty: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()
# The compound mutations under way in each engine, and those that this task is part of.
_changes: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()
_own: ContextVar[tuple["_Change", ...]] = ContextVar("compound_changes", default=())


class _Change:
    """A compound mutation that is not complete, and the graphs that it is about.

    A creature among ``about`` stands for the graph it is in at that moment.
    """

    def __init__(self, about: tuple[Any, ...]) -> None:
        self.about: list[Any] = [one for one in about if one is not None]

    def holds(self, graph_id: str) -> bool:
        return any(getattr(one, "graph_id", one) == graph_id for one in self.about)


def _engine_locks(engine: "Terrarium") -> dict[str, asyncio.Lock]:
    return _locks.setdefault(engine, {})


def dirty_graphs(engine: "Terrarium") -> set[str]:
    """Return the live dirty-graph set for an engine."""
    return _dirty.setdefault(engine, set())


@contextmanager
def suppress(engine: "Terrarium", *about: Any) -> "Iterator[None]":
    """Delay intermediate checkpoints until a compound mutation completes.

    It is ``about`` graphs, by id, or by a creature in them; one that the block itself
    would save joins them. Nobody saves these meanwhile, and every other graph is saved
    as ever. The block is left before its graphs are saved.
    """
    change = _Change(about)
    changes = _changes.setdefault(engine, [])
    changes.append(change)
    token = _own.set((*_own.get(), change))
    try:
        yield
    finally:
        changes.remove(change)
        _own.reset(token)


def is_suppressed(engine: "Terrarium", graph_id: str | None = None) -> bool:
    """Whether ``graph_id`` is not to be saved now; without one, whether this task is
    inside a compound mutation."""
    own = _own.get()
    return any(
        one in own or (graph_id is not None and one.holds(graph_id))
        for one in _changes.get(engine, ())
    )


def note_attendance(engine: "Terrarium", ts: float) -> None:
    """Record who joined and left the channels; a compound mutation is one change."""
    if is_suppressed(engine):
        return
    names = {cid: creature.name for cid, creature in engine._creatures.items()}
    for graph_id, graph in engine._topology.graphs.items():
        if not is_suppressed(engine, graph_id):
            record_attendance(graph, names, ts)


async def preflight_add(
    engine: "Terrarium", graph_id: str, creature, *, will_persist: bool = False
) -> None:
    """Reject a duplicate state namespace before adding to a persisted graph."""
    if graph_id not in engine._session_stores and not will_persist:
        return
    existing_names = {
        existing.name
        for cid in engine._topology.graphs[graph_id].creature_ids
        if (existing := engine._creatures.get(cid)) is not None
        and hasattr(existing, "name")
    }
    if creature.name not in existing_names:
        return
    agent = getattr(creature, "agent", None)
    if agent is not None and hasattr(agent, "stop"):
        try:
            await agent.stop()
        except Exception:
            pass
    raise SessionNotResumableError(
        f"Persisted graph {graph_id!r} already contains creature name "
        f"{creature.name!r}"
    )


async def save_beside(engine: "Terrarium", graph_id: str) -> None:
    """Commit what the session holds on its own thread, so that a checkpoint writes little.

    For a caller that may wait before :func:`checkpoint`; a failure is left for
    the checkpoint to meet again and report.
    """
    store = engine._session_stores.get(graph_id)
    if not isinstance(store, SessionStore):
        return
    try:
        await store.run(store.checkpoint)
    except Exception as exc:
        logger.warning(
            "Saving a graph ahead of its checkpoint failed",
            extra={"graph_id": graph_id, "error": str(exc)},
            exc_info=True,
        )


async def checkpoint(engine: "Terrarium", graph_id: str) -> bool:
    """Persist one graph manifest when the graph owns a live session."""
    if is_suppressed(engine, graph_id):
        for change in _changes.get(engine, ()):
            if change in _own.get() and not change.holds(graph_id):
                change.about.append(graph_id)
        dirty_graphs(engine).add(graph_id)
        return False
    note_attendance(engine, time.time())
    try:
        return await _save(engine, graph_id)
    finally:
        if isinstance(engine._session_stores, ObservingSessionStores):
            engine._session_stores.announce_save(graph_id)


async def _save(engine: "Terrarium", graph_id: str) -> bool:
    dirty = dirty_graphs(engine)
    store = engine._session_stores.get(graph_id)
    graph = engine._topology.graphs.get(graph_id)
    if store is None:
        dirty.discard(graph_id)
        return False
    if graph is None or not graph.resident_ids:
        if hasattr(store, "meta"):
            _manifest.drop_manifest(store, graph_id)
            flush = getattr(store, "flush_or_hold", None)
            if flush is not None:
                flush()
        dirty.discard(graph_id)
        return False
    if not hasattr(store, "meta"):
        _topo_snap.snapshot(engine, graph_id)
        dirty.discard(graph_id)
        return False
    lock = _engine_locks(engine).setdefault(graph_id, asyncio.Lock())
    async with lock:
        try:
            with given_at_once(), getattr(store, "as_one", nullcontext)():
                _manifest.checkpoint_graph(engine, graph_id)
                _topo_snap.snapshot(engine, graph_id)
        except GraphManifestPersistenceError:
            dirty.add(graph_id)
            raise
        except (KeyError, SessionNotResumableError):
            try:
                store.meta[_manifest.MANIFEST_KEY] = None
                flush = getattr(store, "flush_or_hold", None)
                if flush is not None:
                    flush()
            finally:
                _topo_snap.snapshot(engine, graph_id)
                dirty.add(graph_id)
            return False
        except Exception as exc:
            dirty.add(graph_id)
            raise GraphManifestPersistenceError(
                f"Graph {graph_id!r} mutated but its manifest checkpoint failed: {exc}",
                applied=True,
            ) from exc
        try:
            publish_successors(engine, graph_id)
        except Exception as exc:
            dirty.add(graph_id)
            raise GraphManifestPersistenceError(
                f"Graph {graph_id!r} checkpointed but successor publication failed: {exc}",
                applied=True,
            ) from exc
        dirty.discard(graph_id)
        return True


def _has_record(engine: "Terrarium", graph_id: str) -> bool:
    meta = getattr(engine._session_stores.get(graph_id), "meta", None)
    return meta is not None and meta.get(_manifest.MANIFEST_KEY) is not None


async def checkpoint_many(engine: "Terrarium", graph_ids: "Iterable[str]") -> None:
    """Checkpoint every existing persisted graph, those that have no record yet first.

    So a creature that left a graph has its own session before that graph is without it.
    """
    known = {one: _has_record(engine, one) for one in set(graph_ids)}
    for graph_id in sorted(known, key=lambda one: (known[one], one)):
        await checkpoint(engine, graph_id)


def discard(engine: "Terrarium", graph_id: str) -> None:
    """Discard checkpoint bookkeeping for a graph that no longer exists."""
    dirty_graphs(engine).discard(graph_id)
    _engine_locks(engine).pop(graph_id, None)
