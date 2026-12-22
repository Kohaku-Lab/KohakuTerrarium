"""Bring the newest per-creature state under the name its history is read by."""

from typing import Any

from kohakuterrarium.session.store.events.digest_store import (
    digest_key,
    is_digest_key,
)
from kohakuterrarium.session.store.joined.names import JoinedNames
from kohakuterrarium.session.store.records.plugin_state import plugin_state_prefix
from kohakuterrarium.session.vault.io import key_text, read_prefix, scan_keys

_VIEW = "branch_view"
_TRIGGERS = "triggers"
# Conversation checkpoints describe only the part recorded under their own name.
_CHECKPOINTS = ("snapshot_event_id", "snapshot_branch", "branch_snapshots")


def _retarget_trigger(trigger: Any, later: str, head: str) -> Any:
    """A saved channel trigger as it would have been saved under ``head``."""
    if not isinstance(trigger, dict):
        return trigger
    prefix = f"channel_{later}_"
    trigger_id = trigger.get("trigger_id")
    if not isinstance(trigger_id, str) or not trigger_id.startswith(prefix):
        return trigger
    data = dict(trigger.get("data") or {})
    subscriber = data.get("subscriber_id")
    if isinstance(subscriber, str) and subscriber.startswith(f"{later}_"):
        data["subscriber_id"] = f"{head}_{subscriber[len(later) + 1 :]}"
    return {
        **trigger,
        "trigger_id": f"channel_{head}_{trigger_id[len(prefix) :]}",
        "data": data,
    }


def carry_state(state: Any, conversation: Any, joined: JoinedNames) -> None:
    """Copy each history's newest state to its head and drop what no longer fits.

    Rows saved under the later names stay where they are.
    """
    for head, chain in joined.chains.items():
        rows: dict[str, Any] = {}
        view = dict(state.get(f"{head}:{_VIEW}") or {})
        for name in joined.later_names()[head]:
            for key, value in read_prefix(state, f"{name}:", what="creature state"):
                suffix = key_text(key)[len(name) + 1 :]
                if suffix in _CHECKPOINTS or is_digest_key(key_text(key)):
                    continue
                if suffix == _VIEW:
                    view.update(value if isinstance(value, dict) else {})
                    continue
                if suffix == _TRIGGERS and isinstance(value, list):
                    value = [_retarget_trigger(t, name, head) for t in value]
                rows[f"{head}:{suffix}"] = value
            run = state.get(f"run:{name}")
            if run is not None:
                rows[f"run:{head}"] = run
            prefix = plugin_state_prefix(name)
            for key, value in read_prefix(state, prefix, what="plugin state"):
                rows[plugin_state_prefix(head) + key_text(key)[len(prefix) :]] = value
        if view:
            rows[f"{head}:{_VIEW}"] = view
        if rows:
            state.put_many(list(rows.items()))
        if any(segment[0] == head for segment in chain.segments[1:]):
            # The head was written again after another name, so neither its
            # checkpoint nor its digest describes the joined rows.
            for key in map(key_text, scan_keys(state, f"{head}:")):
                if key[len(head) + 1 :] in _CHECKPOINTS or key.startswith(
                    digest_key(head)
                ):
                    state.delete(key)
            if head in conversation:
                conversation.delete(head)
