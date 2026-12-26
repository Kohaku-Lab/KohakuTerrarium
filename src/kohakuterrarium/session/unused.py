"""Tell a session in which something happened from one that was only opened."""

from typing import Any

from kohakuterrarium.core.conversation.file_note import AT_EACH_START
from kohakuterrarium.session.typed_inputs import TYPED_PREFIX
from kohakuterrarium.session.vault.io import key_text, scan_keys

# What starting a creature records by itself. Any other record counts as use.
START_EVENTS = frozenset({"plugin_hook_timing", "activity:session_info"})


def _said(store: Any, agent: str) -> bool:
    """Whether the newest conversation of ``agent`` has more than its prompt."""
    _, row = next(store.lines.heads(agent), (0, None))
    if not isinstance(row, dict):
        return True
    return any(
        one.get("role") != "system" if isinstance(one, dict) else one[1] > 1
        for one in row["pieces"]
    )


def was_used(store: Any) -> bool:
    """Whether the session holds more than the start of its creatures (blocking).

    A turn, a conversation, a channel message, a job, a name, a parent session and a
    typed message that waits all count, and so does every kind of event that a start does not record.
    """
    meta = store.load_meta()
    if meta.get("name") or meta.get("parent_session_ids"):
        return True
    if any(_said(store, key_text(agent)) for agent in store.conversation.keys()):
        return True
    records = (
        store.channels,
        store.subagents,
        store.jobs,
        store.turn_rollup,
    )
    for table in records:
        table.flush_cache()
        if next(iter(scan_keys(table)), None) is not None:
            return True
    if any(store.state[key]["waiting"] for key in scan_keys(store.state, TYPED_PREFIX)):
        return True
    return any(
        event.get("type") not in START_EVENTS and event.get("kind") not in AT_EACH_START
        for namespace in store.event_namespaces()
        for _, event in store._event_rows(namespace, strict=True)
    )
