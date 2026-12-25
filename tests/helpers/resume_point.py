"""A store after one whole turn that may publish a clean continuation point."""

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.resume_point import stage_point

MESSAGES = [
    {"role": "user", "content": "question"},
    {"role": "assistant", "content": "answer"},
]
BRANCH = {"turn_index": 1, "branch_id": 1, "parent_branch_path": []}
COMPACT = {"compact_count": 0, "last_compact_time": 0.0}


def stage_turn(store: SessionStore) -> SessionStore:
    """Record the turn of agent ``plain`` in a new store; closing it publishes."""
    store.init_meta("point", "agent", "/unused", "", ["plain"])
    # A point needs to know the last turn, which is read from here on.
    assert store.max_branch_id("plain", 1) == 0
    for kind, message in zip(("user_message", "assistant_message"), MESSAGES):
        store.append_event("plain", kind, {"content": message["content"]}, **BRANCH)
    store.flush()
    store.save_branch_snapshot(
        "plain",
        MESSAGES,
        branch=BRANCH,
        watermark=store.global_max_event_id,
        compact_state=COMPACT,
    )
    stage_point(store, "plain", MESSAGES, BRANCH, COMPACT)
    return store
