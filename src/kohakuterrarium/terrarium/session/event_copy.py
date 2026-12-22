"""Copy one session store's events into another for graph split / merge."""

from collections.abc import Mapping

from kohakuterrarium.session.store import SessionStore


def _comparable_event(event: dict) -> dict:
    """Event payload as ``append_event`` would store it, minus ``event_id``.

    A copy gains ``spawned_in_turn = turn_index`` when the original predates
    that field, so both sides are normalised before prefix comparison.
    """
    payload = {k: v for k, v in event.items() if k != "event_id"}
    turn_index = payload.get("turn_index")
    if turn_index is not None and "spawned_in_turn" not in payload:
        payload["spawned_in_turn"] = turn_index
    return payload


def _remap_round_anchor(event: dict, event_ids: dict[int, int]) -> dict:
    """Copy a canonical message's anchor into the destination event namespace."""
    copied = dict(event)
    if copied.get("type") == "assistant_message" and "round_start_event_id" in copied:
        anchor = copied["round_start_event_id"]
        copied["round_start_event_id"] = (
            event_ids.get(anchor)
            if isinstance(anchor, int) and not isinstance(anchor, bool)
            else None
        )
    return copied


def _target_namespace(namespace: str, renames: Mapping[str, str]) -> str:
    host, attached, rest = namespace.partition(":attached:")
    return f"{renames.get(host, host)}{attached}{rest}"


def copy_events_into(
    src: SessionStore, dst: SessionStore, renames: Mapping[str, str] | None = None
) -> int:
    """Append events beyond the shared prefix, assigning destination event IDs.

    ``renames`` maps source record keys to the ones they get in ``dst``.
    """
    # This synchronous topology transaction includes all accepted writes.
    for store in (src, dst):
        store.submit(lambda: None).result()
    try:
        src.events.flush_cache()
    except Exception:
        pass
    n = 0
    for agent in src.discover_agents_from_events():
        incoming = src.get_events(agent)
        target = _target_namespace(agent, renames or {})
        shared = 0
        event_ids: dict[int, int] = {}
        for old, new in zip(dst.get_events(target), incoming):
            if _comparable_event(old) != _comparable_event(
                _remap_round_anchor(new, event_ids)
            ):
                break
            event_ids[new["event_id"]] = old["event_id"]
            shared += 1
        for raw in incoming[shared:]:
            data = _remap_round_anchor(raw, event_ids)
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
            _, destination_id = dst.append_event(target, event_type, data, **kwargs)
            event_ids[raw["event_id"]] = destination_id
            n += 1
    return n
