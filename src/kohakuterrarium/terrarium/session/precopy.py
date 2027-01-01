"""Copy sessions off the event loop before a graph merge or split is applied.

:func:`topology_change` wraps one change. It plans the change on a copy of the
topology, copies the affected sessions on worker threads while their creatures
keep running, and then lets the caller apply the change in one loop step. That
step only adds what the sources recorded since, and it is complete without any
preparation, so a copy that no longer matches the change is dropped.
"""

import asyncio
import copy
import sqlite3
from collections.abc import AsyncIterator, Callable, Iterable, Mapping
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from kohakuvault.errors import KohakuVaultError

from kohakuterrarium.errors import SessionError
from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import (
    finish_owned,
    open_owned_store,
)
from kohakuterrarium.session.store.lifecycle.removal import remove_session
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.session.vault.apart.process import run_apart
from kohakuterrarium.session.vault.whole import require_whole
from kohakuterrarium.terrarium.graph.topology import TopologyDelta, TopologyState
from kohakuterrarium.terrarium.session.facts.facts import Facts
from kohakuterrarium.terrarium.session.files import (
    delete_store_files,
    partial_path,
)
from kohakuterrarium.terrarium.session.merge_keys import KeyChanges, clashing_keys
from kohakuterrarium.terrarium.session.session_copy import SessionCopy
from kohakuterrarium.utils.file.atomic import replace_file
from kohakuterrarium.utils.file.beside import make_file
from kohakuterrarium.utils.file.computer import computer_refusal
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium

logger = get_logger(__name__)

_DONE = object()
# How long a change waits for a program that has a session file, such as a backup.
_HELD_SECONDS = 1.0


def new_store(path: str | Path) -> SessionStore:
    """Open a store for copied events as the only writer of its file.

    It is marked with the format the events are written in.
    """
    store = SessionStore(path, writer_lock=True)
    try:
        store.meta["format_version"] = FORMAT_VERSION
    except BaseException:
        store.close(update_status=False)
        raise
    return store


def _is_unused(path: Path) -> bool:
    """Whether no session file or artifact folder exists at ``path``."""
    return not path.exists() and not artifacts_folder(path).exists()


def store_path_for(engine: "Terrarium", graph_id: str) -> Path | None:
    """The file the session of a graph is in, or None without a session dir."""
    base = getattr(engine, "_session_dir", None)
    return None if base is None else current_file(Path(base) / f"{graph_id}.kohakutr")


def split_paths_for(
    engine: "Terrarium", parent: SessionStore, graph_ids: list[str]
) -> list[Path | None]:
    """The session file of each graph that ``parent``'s graph splits into.

    An engine with only a split directory keeps ``parent`` on the first one.
    """
    base = getattr(engine, "_split_dir", None)
    if base is None or getattr(engine, "_session_dir", None) is not None:
        return [store_path_for(engine, gid) for gid in graph_ids]
    others = [current_file(Path(base) / f"{gid}.kohakutr") for gid in graph_ids[1:]]
    return [Path(parent.path), *others]


def same_file(store: SessionStore | None, path: str | Path) -> bool:
    """Whether ``store`` is the file at ``path``."""
    if store is None:
        return False
    return Path(getattr(store, "_path", "")).resolve() == Path(path).resolve()


@dataclass
class _Fresh:
    """A new file holding session copies, until a change claims it."""

    path: Path
    store: SessionStore | None = None
    created: bool = False
    # Whether the file with the name of the session was made for it.
    named: bool = False


@dataclass
class PreparedCopies:
    """Copies made ahead for one change; empty when nothing was prepared."""

    fresh: list[_Fresh] = field(default_factory=list)
    copies: list[SessionCopy] = field(default_factory=list)
    # The files the change took, prepared or new.
    claimed: list[_Fresh] = field(default_factory=list)
    # Stores the change replaced, closed off the loop afterwards.
    retired: list[Callable[[], None]] = field(default_factory=list)
    # The record keys the copies write under other names, by source graph.
    renames: KeyChanges = field(default_factory=dict)
    # What each file of the change says of itself, by its store.
    facts: dict[SessionStore, Facts] = field(default_factory=dict)

    def facts_of(self, store: SessionStore) -> Facts:
        """What the change writes of ``store`` as a whole."""
        return self.facts.setdefault(store, Facts(store))

    def claim(
        self,
        path: str | Path,
        sources: list[SessionStore],
        renames: Mapping[SessionStore, Mapping[str, str]] | None = None,
    ) -> SessionStore:
        """The store to copy ``sources`` into at ``path``, prepared or new."""
        wanted = {id(s): dict((renames or {}).get(s, {})) for s in sources}
        for item in self.fresh:
            if item.path != Path(path) or item.store is None:
                continue
            self.fresh.remove(item)
            made = {id(c.src): c.renames for c in self.copies if c.dst is item.store}
            if made == wanted:
                self.claimed.append(item)
                return item.store
            self.copies = [c for c in self.copies if c.dst is not item.store]
            _discard(item)
            break
        item = _Fresh(Path(path), created=_is_unused(Path(path)))
        item.store = new_store(path)
        self.claimed.append(item)
        return item.store

    def abandon(self) -> None:
        """Close and delete the files of a change that failed (blocking)."""
        while self.claimed:
            _discard(self.claimed.pop())

    def copy(
        self,
        src: SessionStore,
        dst: SessionStore,
        renames: Mapping[str, str] | None = None,
    ) -> SessionCopy:
        """The copy of ``src`` into ``dst``, continued or started."""
        renames = dict(renames or {})
        for prepared in self.copies:
            if (prepared.src, prepared.dst) == (src, dst):
                if prepared.renames == renames:
                    return prepared
        return SessionCopy(src, dst, renames)

    def discard_unclaimed(self) -> None:
        """Close and delete the new files no change took (blocking)."""
        while self.fresh:
            _discard(self.fresh.pop())


def _discard(item: _Fresh) -> None:
    try:
        if item.store is not None and item.created:
            item.store.discard()
        elif item.store is not None:
            item.store.close(update_status=False)
        elif item.named:
            remove_session(item.path)
        if item.created:
            delete_store_files(partial_path(item.path))
    except Exception:
        logger.warning(
            "Unused session copy was not removed", path=str(item.path), exc_info=True
        )


def _publish(item: _Fresh) -> SessionStore:
    """Give a finished partial file its session name and reopen it (blocking)."""
    partial = partial_path(item.path)
    item.store.flush()
    item.store.close(update_status=False)
    item.store = None
    require_whole(partial)
    item.named = make_file(item.path)
    if not item.named:
        raise FileExistsError(f"Another session began at {item.path}")
    if artifacts_folder(partial).is_dir():
        replace_file(artifacts_folder(partial), artifacts_folder(item.path))
    replace_file(partial, item.path)
    with suppress(OSError):
        partial.with_name(f"{partial.name}.lock").unlink(missing_ok=True)
    store = new_store(item.path)
    store.made_file = True
    return store


@asynccontextmanager
async def topology_change(
    engine: "Terrarium",
    graph_ids: Iterable[str],
    change: Callable[[TopologyState], TopologyDelta],
) -> AsyncIterator[None]:
    """Serialize one graph merge or split and copy its sessions beforehand.

    ``change`` applies the planned mutation to a copy of ``graph_ids``. The
    body must apply it to the engine before its first await, and look every
    name up again: the engine may have changed while the copy ran. A failed or
    cancelled copy raises before the engine changes. Changes that keep graph
    membership pass straight through.
    """
    graph_ids = list(graph_ids)
    if plan_change(engine, graph_ids, change) is None:
        yield
        return
    async with engine._topology_lock:
        prepared, done = PreparedCopies(), False
        delta = plan_change(engine, graph_ids, change)
        try:
            if delta is not None:
                if delta.kind == "merge":
                    engine._merging_graphs = tuple(delta.old_graph_ids)
                    prepared.renames = clashing_keys(engine, delta)
                await _prepare(engine, delta, prepared)
                if delta.kind == "split":
                    engine._topology.reserved_graph_ids = delta.new_graph_ids[1:]
            engine._prepared_copies = prepared
            yield
            done = True
        finally:
            engine._prepared_copies = None
            engine._merging_graphs = ()
            engine._topology.reserved_graph_ids = []
            engine._retired_stores.extend(prepared.retired)
            if prepared.fresh:
                await finish_owned(asyncio.to_thread(prepared.discard_unclaimed))
            if not done:
                await drain_retired(engine)


async def close_retired(engine: "Terrarium") -> None:
    """Close the stores that merges and splits replaced, off the loop."""
    if engine._retired_stores:
        async with engine._topology_lock:
            await drain_retired(engine)


async def drain_retired(engine: "Terrarium") -> None:
    """:func:`close_retired` for a caller that holds the topology lock."""
    while engine._retired_stores:
        await finish_owned(asyncio.to_thread(engine._retired_stores.pop(0)))


def plan_change(
    engine: "Terrarium",
    graph_ids: list[str],
    change: Callable[[TopologyState], TopologyDelta],
) -> TopologyDelta | None:
    """The merge or split ``change`` causes; None for anything else.

    A change that is refused plans nothing: applying it reports the error.
    """
    graphs = {
        gid: copy.deepcopy(engine._topology.graphs[gid])
        for gid in graph_ids
        if gid in engine._topology.graphs
    }
    members = {cid: gid for gid, graph in graphs.items() for cid in graph.creature_ids}
    try:
        delta = change(TopologyState(graphs=graphs, creature_to_graph=members))
    except (KeyError, ValueError):
        return None
    return delta if delta.kind in ("merge", "split") else None


def _write_through(store: SessionStore) -> None:
    """Write to the file of ``store``, also when nothing waits; a failure propagates.

    A file that another program has is told of soon: the store itself would wait for
    it with every table, and go on trying.
    """
    try:
        run_apart("take_writing", store.path, busy=_HELD_SECONDS)
        _write_now(store)
    except (KohakuVaultError, sqlite3.Error, OSError) as error:
        if refusal := computer_refusal(error, store.path):
            raise refusal from error
        raise


def _write_now(store: SessionStore) -> None:
    if (version := store.meta.get("format_version")) is not None:
        store.meta["format_version"] = version
    store.flush()


async def _prepare(
    engine: "Terrarium", delta: TopologyDelta, prepared: PreparedCopies
) -> None:
    stores = engine._session_stores
    kept = delta.new_graph_ids[0]
    origins = [kept, *(gid for gid in delta.old_graph_ids if gid != kept)]
    sources = {
        stores[gid]: prepared.renames.get(gid, {}) for gid in origins if gid in stores
    }
    if not sources:
        return
    # A file that cannot be written now ends the change before anything is copied.
    for source in sources:
        await source.run(_write_through, source)
    # A merge has one target; a split gives each child its own.
    if delta.kind == "merge":
        targets = [(gid, store_path_for(engine, gid)) for gid in delta.new_graph_ids]
    else:
        paths = split_paths_for(engine, next(iter(sources)), delta.new_graph_ids)
        targets = list(zip(delta.new_graph_ids, paths))
    for gid, path in targets:
        if path is None:
            # Without a session dir a merge keeps the first store, a split copies nothing.
            into = next(iter(sources)) if delta.kind == "merge" else None
        else:
            into = stores.get(gid) if same_file(stores.get(gid), path) else None
        if into is not None:
            for source, renames in sources.items():
                if source is not into:
                    await _warm(engine, prepared, source, into, renames)
        elif path is not None:
            await _warm_fresh(engine, prepared, path, sources)
    for made in prepared.copies:
        await _advance(engine, made)
    _refuse_shutdown(engine)


async def _warm_fresh(
    engine: "Terrarium",
    prepared: PreparedCopies,
    path: Path,
    sources: dict[SessionStore, dict[str, str]],
) -> None:
    created = _is_unused(path)
    item = _Fresh(path, created=created)
    prepared.fresh.append(item)
    if not created:
        item.store = await open_owned_store(new_store, path)
        for source, renames in sources.items():
            await _warm(engine, prepared, source, item.store, renames)
        return
    partial = partial_path(path)
    await asyncio.to_thread(delete_store_files, partial)
    item.store = await open_owned_store(new_store, partial)
    copies = [
        await _warm(engine, prepared, source, item.store, renames)
        for source, renames in sources.items()
    ]
    try:
        item.store = await open_owned_store(_publish, item)
    except (OSError, KohakuVaultError):
        # The change then copies on its own; a held file only costs the head start.
        logger.warning("Session copy was not published", path=str(path), exc_info=True)
        prepared.fresh.remove(item)
        prepared.copies = [made for made in prepared.copies if made not in copies]
        await finish_owned(asyncio.to_thread(_discard, item))
        return
    for made in copies:
        made.reopened(item.store)


async def _warm(
    engine: "Terrarium",
    prepared: PreparedCopies,
    src: SessionStore,
    dst: SessionStore,
    renames: dict[str, str],
) -> SessionCopy:
    made = await dst.run(SessionCopy, src, dst, renames)
    prepared.copies.append(made)
    await _advance(engine, made)
    return made


async def _advance(engine: "Terrarium", made: SessionCopy) -> None:
    """Run the pieces one by one on the destination's own thread."""
    pieces = made.warm()
    while await made.dst.run(next, pieces, _DONE) is not _DONE:
        _refuse_shutdown(engine)


def _refuse_shutdown(engine: "Terrarium") -> None:
    if engine._shutting_down:
        raise SessionError("The engine shut down while a session was being copied")
