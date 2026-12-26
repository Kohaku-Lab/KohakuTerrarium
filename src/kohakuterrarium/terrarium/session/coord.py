"""Session merge/split coordinator for the Terrarium engine.

When the engine's topology changes such that the membership of a graph
shifts (two graphs merging into one, or one graph fragmenting into
several), the session stores attached to those graphs must follow the
same shape — otherwise the user would lose history.  The rule:

- **Merge** (two graphs become one): create a new store, copy events
  from both old stores into it, attach to the merged graph.
- **Split** (one graph becomes two): copy the old store into each new
  graph, so each child carries the full pre-split history.
- Topology changes that don't affect membership reuse the existing
  store.

Only graphs that already had a session attached are coordinated; an
unattached graph stays unattached on the other side.

The coordinator is only called from inside ``terrarium.channels``;
external callers should go through ``Terrarium.connect`` /
``Terrarium.disconnect``.
"""

from collections.abc import Iterable, Mapping
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

import kohakuterrarium.terrarium.drive.topology as _drive_topology
import kohakuterrarium.terrarium.graph.leftovers as _topo_leftovers
from kohakuterrarium.terrarium.session.event_ids import EventIdMap
from kohakuterrarium.terrarium.session.facts.facts import TEAM, Facts, delete_meta
from kohakuterrarium.terrarium.session.handoff import hand_off_agent
from kohakuterrarium.terrarium.session.joined_name import (
    NAME_KEYS,
    Named,
    is_chosen,
    name_that_stays,
    write_name,
)
from kohakuterrarium.terrarium.session.merge_keys import (
    KeyChanges,
    clashing_keys,
    merge_order,
)
from kohakuterrarium.terrarium.session.precopy import (
    PreparedCopies,
    same_file,
    split_paths_for,
    store_path_for,
)
from kohakuterrarium.terrarium.session.shown_name import name_in_meta
from kohakuterrarium.terrarium.session.split_name import (
    base_name,
    keep_name,
    name_joined,
    name_split_off,
)
from kohakuterrarium.terrarium.session.successor import stage_successor
from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.session.attach.service import attached_outputs
from kohakuterrarium.session.store.records.guests import places_of
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.team.steps import BEFORE_KEY, graph_before
from kohakuterrarium.terrarium.creature.naming import (
    is_renamed,
    pin_wiring,
    record_key,
    set_record_key,
)
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium
    from kohakuterrarium.terrarium.graph.topology import TopologyDelta

logger = get_logger(__name__)


# Per source store, the id every copied event has in the new store.
EventIds = dict[SessionStore, dict[str, EventIdMap]]
# Per source store, the record keys that change in the new store.
Renames = dict[SessionStore, dict[str, str]]


def _copy_session(
    source: SessionStore,
    destination: SessionStore,
    names: Iterable[str],
    event_ids: EventIds | None,
    prepared: PreparedCopies,
    *,
    duplicate: bool = False,
    renames: Renames | None = None,
) -> None:
    """Copy events and records.

    ``names`` are the creatures moving along, as ``source`` calls them.
    """
    copy = prepared.copy(source, destination, (renames or {}).get(source))
    copied = copy.finish(names, duplicate=duplicate)
    if event_ids is not None:
        event_ids[source] = copied


def merge_session_stores(
    old_stores: list[SessionStore],
    new_path: str | Path,
    live: dict[SessionStore, list[str]] | None = None,
    event_ids: EventIds | None = None,
    prepared: PreparedCopies | None = None,
    renames: Renames | None = None,
) -> SessionStore:
    """Build a new store at ``new_path`` containing every event and record
    from every ``old_stores`` entry.  Returns the new store.

    ``live`` names the creatures whose state each source is authoritative for;
    ``event_ids`` receives the id translation of each source; ``prepared``
    supplies copies made ahead; ``renames`` holds, by source, the record keys
    that change in the merged store. Meta carries
    ``parent_session_ids`` so a viewer can render a fork/merge history.
    """
    prepared = prepared or PreparedCopies()
    new_store = prepared.claim(new_path, old_stores, renames)
    for old in old_stores:
        names = (live or {}).get(old, ())
        try:
            _copy_session(old, new_store, names, event_ids, prepared, renames=renames)
        except BaseException:
            prepared.abandon()
            raise
    facts = prepared.facts_of(new_store)
    facts.begin()
    # The first says how to build it again, as far as it can be read.
    facts.inherit(old_stores)
    facts.join(old_stores, renames or {})
    logger.info(
        "Merged session stores",
        sources=[str(old.path) for old in old_stores],
        new_path=str(new_path),
    )
    return new_store


def split_session_store(
    old_store: SessionStore,
    new_paths: list[str | Path],
    live: list[list[str]] | None = None,
    event_ids: list[EventIds] | None = None,
    prepared: PreparedCopies | None = None,
) -> list[SessionStore]:
    """Duplicate ``old_store`` into one new store per ``new_paths``.

    ``live`` names the creatures of each child; ``event_ids`` receives one id
    translation per child; ``prepared`` supplies copies made ahead.
    """
    prepared = prepared or PreparedCopies()
    new_stores: list[SessionStore] = []
    for index, path in enumerate(new_paths):
        copied: EventIds = {}
        names = live[index] if live is not None else ()
        try:
            new_store = prepared.claim(path, [old_store])
            _copy_session(old_store, new_store, names, copied, prepared, duplicate=True)
        except BaseException:
            prepared.abandon()
            raise
        if event_ids is not None:
            event_ids.append(copied)
        facts = prepared.facts_of(new_store)
        facts.begin()
        facts.inherit([old_store], new_identity=True)
        facts.split_from(old_store)
        new_stores.append(new_store)
    logger.info(
        "Split session store",
        source=str(old_store.path),
        new_paths=[str(p) for p in new_paths],
    )
    return new_stores


# ---------------------------------------------------------------------------
# engine-level hooks — called from channels.connect_creatures /
# channels.disconnect_creatures.
# ---------------------------------------------------------------------------


def _prepared(engine: "Terrarium") -> PreparedCopies:
    """The copies made ahead for the change being applied, if any."""
    return getattr(engine, "_prepared_copies", None) or PreparedCopies()


def _retire_store(engine: "Terrarium", store: SessionStore) -> None:
    """Close a replaced store, off the loop when the change was prepared."""
    prepared = getattr(engine, "_prepared_copies", None)
    if prepared is None:
        _close_superseded(store)
    else:
        prepared.retired.append(partial(_close_superseded, store))


def _close_superseded(store: SessionStore) -> None:
    """Close a store that merge/split has replaced.

    ``update_status=False``: the history moved to the survivor, so the
    superseded file must not flip to ``paused`` and reappear as a
    resumable ghost.
    """
    try:
        store.set_conversation_open(False)
        store.update_status("completed")
        store.checkpoint()
    except Exception:
        logger.warning(
            "session merge/split: superseded lifecycle update failed",
            exc_info=True,
        )
    try:
        store.close(update_status=False)
    except Exception:
        logger.warning(
            "session merge/split: superseded store close failed", exc_info=True
        )


def separate_merged_keys(engine: "Terrarium", delta: "TopologyDelta") -> KeyChanges:
    """Give creatures of a merge that share a record key different ones.

    Runs before the merged graph's triggers and stores are rebuilt. The
    creatures of the surviving store keep their keys. The result also renames
    the rows of departed creatures that would mix with another history.
    """
    if delta.kind != "merge" or not delta.new_graph_ids:
        return {}
    changes = clashing_keys(engine, delta, _prepared(engine).renames)
    ids = delta.old_creature_ids_by_graph
    for gid in merge_order(engine, delta):
        members = [
            engine._creatures[cid]
            for cid in sorted(ids.get(gid, ()))
            if cid in engine._creatures
        ]
        for creature in filter(is_renamed, members):
            for alias in (record_key(creature), *creature.former_names):
                pin_wiring(members, alias)
        for creature in members:
            new_key = changes.get(gid, {}).get(record_key(creature))
            if new_key is not None:
                output = getattr(creature.agent, "_session_output", None)
                if output is not None:
                    output.flush_sync()
                set_record_key(creature, new_key)
    return changes


def apply_merge(
    engine: "Terrarium",
    delta: "TopologyDelta",
    renames: KeyChanges | None = None,
    *,
    into: str = "",
) -> None:
    """Coordinate session-store side of a graph merge.

    ``renames`` is what :func:`separate_merged_keys` returned; ``into`` is the graph
    that the other one joins, empty where nobody says it.
    """
    if delta.kind != "merge" or not delta.new_graph_ids:
        return
    keep_gid = delta.new_graph_ids[0]
    drop_gids = [g for g in delta.old_graph_ids if g != keep_gid]
    keep_graph = engine._topology.graphs.get(keep_gid)
    if keep_graph is not None and any(
        graph_id in engine._session_stores for graph_id in delta.old_graph_ids
    ):
        merged_names = [
            creature.name
            for cid in keep_graph.creature_ids
            if (creature := engine._creatures.get(cid)) is not None
            and hasattr(creature, "name")
        ]
        duplicates = sorted(
            {name for name in merged_names if merged_names.count(name) > 1}
        )
        if duplicates:
            raise SessionNotResumableError(
                "Cannot merge persisted graphs with duplicate creature names: "
                + ", ".join(duplicates)
            )
    # Capture every source graph's Drive rows synchronously before any store
    # closes, so the async topology drain can move them into the survivor's
    # repository. This is a no-op on a Drive-disabled engine.
    _drive_topology.stash_merge(engine, keep_gid, list(delta.old_graph_ids))
    prepared = _prepared(engine)
    source_gids = [keep_gid, *drop_gids]
    # Snapshot each source graph's store + ownership BEFORE remapping —
    # the survivor is reused, but every other owned store is superseded
    # and must be closed (else its handle/writer-lock leaks forever).
    source_stores: dict[str, SessionStore] = {}
    for gid in source_gids:
        s = engine._session_stores.get(gid)
        if s is not None:
            source_stores[gid] = s
    if not source_stores:
        return
    old_stores = list(source_stores.values())
    metas = {gid: _meta_of(store) for gid, store in source_stores.items()}
    named = _name_that_stays(engine, delta, metas, into)
    changed = {
        store: dict((renames or {}).get(gid, {}))
        for gid, store in source_stores.items()
    }
    previous = {
        creature_id: key
        for keys in changed.values()
        for key, creature_id in keys.items()
    }
    live = {
        store: [
            previous.get(name, name)
            for name in _creature_names(
                engine, delta.old_creature_ids_by_graph.get(gid, ())
            )
        ]
        for gid, store in source_stores.items()
    }
    event_ids: EventIds = {}
    before = graph_before(old_stores, changed)
    _flush_graph_outputs(engine, old_stores)
    owned = getattr(engine, "_owned_sessions", None)
    owned_source_gids = {
        gid for gid in source_gids if owned is not None and gid in owned
    }
    new_path = store_path_for(engine, keep_gid)
    if new_path is None:
        # No persistence configured — keep the first store as the
        # "merged" one; later writes simply land in it.  Drop the others'
        # references from the engine.
        kept = old_stores[0]
        first_source_gid = next(iter(source_stores))
        kept_owned = first_source_gid in owned_source_gids
        _merge_into_existing_store(
            kept, old_stores[1:], live, event_ids, prepared, changed
        )
    else:
        kept_store = engine._session_stores.get(keep_gid)
        if same_file(kept_store, new_path):
            # The merge target is the kept graph's existing file —
            # opening a second SessionStore at that path and copying
            # the kept store back into itself would duplicate every
            # row.  Instead reuse the live kept store and only copy
            # events from the OTHER (dropped) old stores into it.
            kept = kept_store
            for old in old_stores:
                if old is kept_store:
                    continue
                _copy_session(
                    old,
                    kept,
                    live[old],
                    event_ids,
                    prepared,
                    renames=changed,
                )
            prepared.facts_of(kept).join(old_stores, changed)
            kept_owned = keep_gid in owned_source_gids
        else:
            # A brand-new file is minted here; the engine now holds its
            # handle, so it is engine-owned regardless of the sources.
            kept = merge_session_stores(
                old_stores, new_path, live, event_ids, prepared, changed
            )
            kept_owned = True
    # Observers read the metadata when the graph gets its store.
    try:
        if source_stores.get(named.graph_id) is not kept:
            _call_like(kept, named, metas.get(named.graph_id, {}))
        name_joined(kept, [m for gid, m in metas.items() if gid != named.graph_id])
        _refresh_graph_meta(engine, keep_gid, kept)
        _begin_after(kept, before)
    except BaseException:
        prepared.abandon()
        raise
    engine._session_stores[keep_gid] = kept
    for gid in drop_gids:
        engine._session_stores.pop(gid, None)
    # Retirement applies to every source; ownership only controls closing.
    for gid, store in source_stores.items():
        if store is kept:
            continue
        stage_successor(engine, store, [kept])
        if gid in owned_source_gids:
            _retire_store(engine, store)
    if owned is not None:
        for gid in source_gids:
            owned.discard(gid)
        if kept_owned:
            owned.add(keep_gid)
    # Unresolved replay remnants follow the surviving graph — the
    # post-merge snapshot would otherwise erase them.
    _topo_leftovers.transfer_leftovers(engine, source_gids, keep_gid)
    _attach_store_to_graph(engine, keep_gid, kept, event_ids, previous)
    _tell_missing(engine, keep_gid, prepared.facts_of(kept))


def apply_split(
    engine: "Terrarium",
    delta: "TopologyDelta",
) -> None:
    """Coordinate session-store side of a graph split."""
    if delta.kind != "split" or not delta.old_graph_ids:
        return
    parent_gid = delta.old_graph_ids[0]
    # Capture the parent graph's Drive rows synchronously before its store
    # closes, so the async drain can redistribute them according to the child
    # graph placement policy. This is a no-op on a Drive-disabled engine.
    _drive_topology.stash_split(engine, parent_gid, list(delta.new_graph_ids))
    parent = engine._session_stores.get(parent_gid)
    if parent is None:
        return
    owned = getattr(engine, "_owned_sessions", None)
    parent_owned = owned is not None and parent_gid in owned
    prepared = _prepared(engine)
    _flush_graph_outputs(engine, [parent])
    new_paths = split_paths_for(engine, parent, delta.new_graph_ids)
    if any(p is None for p in new_paths):
        # No session_dir — keep the parent on the largest new graph
        # (the kept one, which by topology convention is
        # ``new_graph_ids[0]``) and copy nothing onto the others.
        keep_gid = delta.new_graph_ids[0]
        engine._session_stores[keep_gid] = parent
        for gid in delta.old_graph_ids:
            if gid != keep_gid:
                engine._session_stores.pop(gid, None)
        for gid in delta.new_graph_ids[1:]:
            _attach_store_to_graph(engine, gid, None)
        facts = prepared.facts_of(parent)
        facts.write(TEAM, partial(_refresh_graph_meta, engine, keep_gid, parent))
        _tell_missing(engine, keep_gid, facts)
        if owned is not None:
            for gid in delta.old_graph_ids:
                owned.discard(gid)
            if parent_owned:
                owned.add(keep_gid)
        _topo_leftovers.distribute_leftovers(engine, parent_gid, [keep_gid])
        return
    # The largest child keeps the original graph_id, so when the parent's own
    # file IS ``<parent_gid>.kohakutr`` one child's target path equals the
    # parent's still-open path. Opening a second ``SessionStore`` there would
    # duplicate every event and race the parent's live connection (surfacing as
    # ``SQLite error: disk I/O error`` under WAL); reuse the live parent store
    # for that child instead. Only the OTHER children get a fresh duplicate.
    # Mirrors the same-path reuse ``apply_merge`` already performs.
    reuse_gid = next(
        (gid for gid, p in zip(delta.new_graph_ids, new_paths) if same_file(parent, p)),
        None,
    )
    fresh = [
        (gid, p) for gid, p in zip(delta.new_graph_ids, new_paths) if gid != reuse_gid
    ]
    live = [
        _creature_names(engine, engine._topology.graphs[gid].creature_ids)
        for gid, _ in fresh
    ]
    before = _meta_of(parent)
    called = {*(before.get("agents") or ())}
    for gid in delta.new_graph_ids:
        called.update(_shown_names(engine, gid))
    base = base_name(before, called)
    event_ids: list[EventIds] = []
    whole = graph_before([parent])
    new_stores = (
        split_session_store(parent, [p for _, p in fresh], live, event_ids, prepared)
        if fresh
        else []
    )
    for (gid, _), store, copied in zip(fresh, new_stores, event_ids):
        if gid == parent_gid:
            keep_name(store, before)
        else:
            name_split_off(store, base, _shown_names(engine, gid))
        refresh = partial(_refresh_graph_meta, engine, gid, store)
        prepared.facts_of(store).write(TEAM, refresh)
        _begin_after(store, whole)
        engine._session_stores[gid] = store
    for (gid, _), store, copied in zip(fresh, new_stores, event_ids):
        _attach_store_to_graph(engine, gid, store, copied)
        _tell_missing(engine, gid, prepared.facts_of(store))
    if reuse_gid is not None:
        # The part that goes on in the file of the whole has its lineage too.
        facts = prepared.facts_of(parent)
        facts.split_from(parent)
        engine._session_stores[reuse_gid] = parent
        _attach_store_to_graph(engine, reuse_gid, parent)
        facts.write(TEAM, partial(_refresh_graph_meta, engine, reuse_gid, parent))
        _tell_missing(engine, reuse_gid, facts)
    elif parent_gid not in delta.new_graph_ids:
        # The parent's graph_id is not among the children (defensive — the
        # largest child normally keeps it); drop its stale map entry.
        engine._session_stores.pop(parent_gid, None)
    # A parent without a retained child has ambiguous split successors.
    if reuse_gid is None:
        stage_successor(engine, parent, new_stores, kind="split")
        if parent_owned:
            _retire_store(engine, parent)
    if owned is not None:
        for gid in delta.old_graph_ids:
            owned.discard(gid)
        for gid, _ in fresh:
            owned.add(gid)
        if reuse_gid is not None and parent_owned:
            owned.add(reuse_gid)
    _topo_leftovers.distribute_leftovers(engine, parent_gid, list(delta.new_graph_ids))


def _begin_after(store: SessionStore, before: dict[str, Any]) -> None:
    """Have a file that others were copied into say how the team was until then."""
    store.state[BEFORE_KEY] = before


def _meta_of(store: SessionStore) -> dict:
    try:
        return store.load_meta()
    except Exception:
        logger.warning("session meta unreadable", exc_info=True)
        return {}


def _name_that_stays(
    engine: "Terrarium",
    delta: "TopologyDelta",
    metas: Mapping[str, Mapping[str, Any]],
    into: str,
) -> Named:
    """The graph of a merge whose name the joined session keeps."""
    sides = []
    for gid in delta.old_graph_ids:
        ids, meta = delta.old_creature_ids_by_graph.get(gid, ()), metas.get(gid, {})
        members = [engine._creatures[cid] for cid in ids if cid in engine._creatures]
        names = [name for c in members if (name := getattr(c, "name", ""))]
        name = name_in_meta(
            meta, next(iter(names), gid), creatures=[{"name": name} for name in names]
        )
        created = str(meta.get("created_at") or "")
        sides.append(Named(gid, name, is_chosen(meta), len(ids), created))
    return name_that_stays(sides, into)


def _call_like(store: SessionStore, named: Named, meta: Mapping[str, Any]) -> None:
    """Give the session of ``store`` the name of ``named``, whose metadata is ``meta``."""
    for key in NAME_KEYS:
        if meta.get(key):
            store.meta[key] = meta[key]
        else:
            delete_meta(store, key)
    if not meta.get("name"):
        write_name(store.meta, named.name, chosen=False)


def _own_creatures(engine: "Terrarium", graph_id: str) -> list[Any]:
    """A graph's own creatures, privileged ones first."""
    ids = engine._topology.graphs[graph_id].resident_ids
    creatures = [engine._creatures[cid] for cid in ids if cid in engine._creatures]
    return sorted(creatures, key=lambda c: not getattr(c, "is_privileged", False))


def _shown_names(engine: "Terrarium", graph_id: str) -> list[str]:
    """The names of a graph's own creatures, privileged ones first."""
    creatures = _own_creatures(engine, graph_id)
    return [name for c in creatures if (name := getattr(c, "name", ""))]


def _creature_names(engine: "Terrarium", ids: Iterable[str]) -> list[str]:
    """The namespace each live creature records under."""
    creatures = (engine._creatures.get(cid) for cid in ids)
    return [record_key(creature) for creature in creatures if creature is not None]


def _flush_graph_outputs(engine: "Terrarium", stores: list[SessionStore]) -> None:
    """Persist open segments before copying history and replacing output sinks."""
    for creature in engine._creatures.values():
        output = getattr(creature.agent, "_session_output", None)
        if output is not None and output._store in stores:
            output.flush_sync()
    for store in stores:
        for output in attached_outputs(store):
            output.flush_sync()
        store.submit(store.flush).result()


def _merge_into_existing_store(
    destination: SessionStore,
    sources: list[SessionStore],
    live: dict[SessionStore, list[str]],
    event_ids: EventIds,
    prepared: PreparedCopies,
    renames: Renames,
) -> None:
    """Preserve source histories when a merge reuses an attached store."""
    for source in sources:
        _copy_session(
            source, destination, live[source], event_ids, prepared, renames=renames
        )
    facts = prepared.facts_of(destination)
    facts.join([destination, *sources], renames, with_theirs=True)
    destination.flush()


def _refresh_graph_meta(
    engine: "Terrarium", graph_id: str, store: SessionStore
) -> None:
    """Update ``store.meta`` so it reflects the post-split graph membership.

    A split can leave a graph holding a single creature; the studio
    persistence layer (``studio.persistence.resume._resolve_session_kind``)
    keys on ``config_type`` + ``agents`` to decide whether to resume
    such a session as a creature or terrarium.  Without this refresh
    the saved meta would still claim the original (pre-split) creature
    list, so resume would build a multi-creature terrarium for what
    is now a solo creature.
    """
    g = engine._topology.graphs.get(graph_id)
    if g is None:
        return
    creatures = g.resident_ids
    agents: list[str] = []
    for cid in creatures:
        c = engine._creatures.get(cid)
        if c is None:
            continue
        agents.append(record_key(c))
    store.meta["agents"] = agents
    store.meta["config_type"] = "agent" if len(agents) <= 1 else "terrarium"
    store.meta["config_path"] = None
    delete_meta(store, "config_snapshot")
    delete_meta(store, "runtime_topology")
    store.flush()


def _tell_missing(engine: "Terrarium", graph_id: str, facts: Facts) -> None:
    """Tell the user in one conversation of a graph which facts were not written."""
    if not facts.missing:
        return
    first = next(iter(_own_creatures(engine, graph_id)), None)
    if first is not None:
        facts.tell(first.agent)


def _attach_store_to_graph(
    engine: "Terrarium",
    graph_id: str,
    store: SessionStore | None,
    event_ids: EventIds | None = None,
    previous_keys: Mapping[str, str] | None = None,
) -> None:
    """Point every creature in ``graph_id`` at ``store``.

    Uses the same path as :meth:`Terrarium.attach_session` — calls
    ``Agent.attach_session_store`` so the ``SessionOutput`` sink, the
    trigger / sub-agent / compact managers, and any saved compact_count
    all get re-wired.  A direct ``c.agent.session_store = store`` would
    leave a dangling field with no sink, so events on the merged
    creature never reach the merged store.

    No ``session_store is not None`` gate — newly-added creatures
    coming from an unpersisted graph (the typical merge case) start
    with ``session_store = None`` and explicitly need the merged store
    attached, not skipped.

    ``event_ids`` translates what a running agent recorded in the store it
    leaves; ``previous_keys`` maps a changed record key to the one used there.
    """
    g = engine._topology.graphs.get(graph_id)
    if g is None:
        return
    for cid in g.creature_ids:
        c = engine._creatures.get(cid)
        if c is None:
            continue
        if hasattr(c.agent, "attach_session_store"):
            previous = getattr(c.agent, "session_store", None)
            hand_off_agent(
                c.agent,
                store,
                (event_ids or {}).get(previous) or {},
                previous_key=(previous_keys or {}).get(cid),
            )
        elif hasattr(c.agent, "session_store"):
            c.agent.session_store = store
    if store is not None and g.guests:
        there = filter(None, map(engine._creatures.get, g.guests))
        store.note_guests(places_of(there))
