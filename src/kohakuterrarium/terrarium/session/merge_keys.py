"""Record keys that must change so that two merged sessions stay apart."""

from collections.abc import Mapping
from typing import TYPE_CHECKING

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.discovery import is_agent
from kohakuterrarium.terrarium.creature.ids import next_free
from kohakuterrarium.terrarium.creature.naming import joined_keys, record_key
from kohakuterrarium.terrarium.session.event_copy import comparable_event

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium
    from kohakuterrarium.terrarium.graph.topology import TopologyDelta

# Per graph of a merge, the record keys that change and what they change to: a
# free one named after the live creature's id, or after the departed one's graph.
KeyChanges = dict[str, dict[str, str]]


def merge_order(engine: "Terrarium", delta: "TopologyDelta") -> list[str]:
    """The graphs of a merge, first the one whose record keys all stay."""
    kept = delta.new_graph_ids[0]
    order = [kept, *(gid for gid in delta.old_graph_ids if gid != kept)]
    return sorted(order, key=lambda gid: gid not in engine._session_stores)


def clashing_keys(
    engine: "Terrarium",
    delta: "TopologyDelta",
    planned: Mapping[str, Mapping[str, str]] | None = None,
) -> KeyChanges:
    """The record keys that must change when ``delta`` merges its graphs.

    Two live creatures never share a key. A departed creature's rows keep
    theirs when both sessions hold the same history under it. ``planned``
    changes, computed before the merge, stay part of the result.
    """
    first, *others = merge_order(engine, delta)
    base = engine._session_stores.get(first)
    live = set(_live_keys(engine, delta, first))
    recorded = _recorded_keys(base)
    joined = joined_keys(engine, first)
    changes: KeyChanges = {}
    for gid in others:
        store = engine._session_stores.get(gid)
        members = _live_keys(engine, delta, gid)
        changed = changes[gid] = dict((planned or {}).get(gid, {}))
        keys = dict.fromkeys([*members, *_recorded_keys(store)])
        used = {*live, *recorded, *joined, *keys, *_new_keys(changes)}
        for key in keys:
            clash = key in joined or (key in live and key in members)
            if not clash and key in live | recorded:
                clash = not _same_history(base, store, key)
            if clash and key not in changed:
                changed[key] = next_free(members.get(key, f"{key}_{gid}"), used)
                used.add(changed[key])
    return changes


def _new_keys(changes: KeyChanges) -> set[str]:
    return {new for changed in changes.values() for new in changed.values()}


def _live_keys(
    engine: "Terrarium", delta: "TopologyDelta", graph_id: str
) -> dict[str, str]:
    """Record key → creature id of the graph's creatures."""
    ids = sorted(delta.old_creature_ids_by_graph.get(graph_id, ()))
    return {
        record_key(engine._creatures[cid]): cid
        for cid in ids
        if cid in engine._creatures
    }


def _recorded_keys(store: SessionStore | None) -> set[str]:
    return set() if store is None else {n for n in store.event_ends() if is_agent(n)}


def _same_history(a: SessionStore | None, b: SessionStore | None, key: str) -> bool:
    """Whether both logs of ``key`` begin with the same event."""
    first = [_first_event(store, key) for store in (a, b)]
    return None not in first and first[0] == first[1]


def _first_event(store: SessionStore | None, key: str) -> dict | None:
    if store is None:
        return None
    rows = store.iter_events(key, 0, store.event_ends().get(key, 0))
    return next((comparable_event(event) for _, event in rows), None)
