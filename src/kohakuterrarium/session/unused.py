"""Tell a session in which something happened from one that was only opened."""

from typing import Any

from kohakuterrarium.session.vault.io import scan_keys

# What starting a creature records by itself. Any other record counts as use.
_START_EVENTS = frozenset({"plugin_hook_timing", "activity:session_info"})


def was_used(store: Any) -> bool:
    """Whether the session holds more than the start of its creatures (blocking).

    A turn, a channel message, a job, a name and a parent session all count, and
    so does every kind of event that a start does not record.
    """
    meta = store.load_meta()
    if meta.get("name") or meta.get("parent_session_ids"):
        return True
    for table in (store.channels, store.subagents, store.jobs, store.turn_rollup):
        table.flush_cache()
        if next(iter(scan_keys(table)), None) is not None:
            return True
    return any(
        event.get("type") not in _START_EVENTS
        for namespace in store.event_namespaces()
        for _, event in store._event_rows(namespace, strict=True)
    )
