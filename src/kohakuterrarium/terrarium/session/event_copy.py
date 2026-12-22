"""Copy one session store's events into another for graph split / merge."""

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.session.event_ids import EventIdMap, remap_references

# Compaction records are matched by content: their id references depend on
# which store the record was written to.
_POSITIONAL_FIELDS = frozenset(
    {
        "event_id",
        "replaced_from_event_id",
        "replaced_to_event_id",
        "compact_result_event_ids",
    }
)


def _comparable_event(event: dict) -> dict:
    """Event payload as ``append_event`` would store it, minus positional ids.

    A copy gains ``spawned_in_turn = turn_index`` when the original predates
    that field, so both sides are normalised before prefix comparison.
    """
    payload = {k: v for k, v in event.items() if k not in _POSITIONAL_FIELDS}
    turn_index = payload.get("turn_index")
    if turn_index is not None and "spawned_in_turn" not in payload:
        payload["spawned_in_turn"] = turn_index
    return payload


def copy_events_into(
    src: SessionStore,
    dst: SessionStore,
    event_ids: dict[str, EventIdMap] | None = None,
) -> int:
    """Append events beyond the shared prefix, assigning destination event IDs.

    ``event_ids`` receives one source → destination map per event namespace.
    """
    # This synchronous topology transaction includes all accepted writes.
    for store in (src, dst):
        store.submit(lambda: None).result()
    try:
        src.events.flush_cache()
    except Exception:
        pass
    n = 0
    for agent in src.event_namespaces():
        incoming = src.get_events(agent)
        shared = 0
        ids = EventIdMap()
        if event_ids is not None:
            event_ids[agent] = ids
        for old, new in zip(dst.get_events(agent), incoming):
            if _comparable_event(old) != _comparable_event(remap_references(new, ids)):
                break
            ids.add(new["event_id"], old["event_id"])
            shared += 1
        for raw in incoming[shared:]:
            data = remap_references(raw, ids)
            event_type = data.pop("type", "event")
            # ``append_event`` sets event_id itself; clear any stale id.
            data.pop("event_id", None)
            kwargs = {}
            for fld in ("turn_index", "spawned_in_turn", "branch_id"):
                if fld in data:
                    kwargs[fld] = data.pop(fld)
            if "parent_branch_path" in data:
                pbp = data.pop("parent_branch_path")
                if isinstance(pbp, list):
                    kwargs["parent_branch_path"] = [tuple(p) for p in pbp]
            _, destination_id = dst.append_event(agent, event_type, data, **kwargs)
            ids.add(raw["event_id"], destination_id)
            n += 1
    return n
