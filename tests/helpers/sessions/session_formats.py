"""Bring a session file into an older format, or change what it has saved."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.conversation.snapshot import (
    load_records,
    saved_agents,
    saved_as_a_whole,
)

Change = Callable[[list], list]
Saved = tuple[list[dict[str, Any]], list[dict] | None]


def _saved(store: SessionStore, agent: str) -> Saved:
    """The checkpoints that KT had of the conversations of ``agent``, and the newest."""
    if not store.lines.last(agent):
        return load_records(store, agent), saved_as_a_whole(store, agent)
    records: list[dict[str, Any]] = []
    for number, row in store.lines.heads(agent):
        path = row["path"]
        if not path or any(one["path"][: len(path)] == path for one in records):
            continue
        records.append(
            {
                "path": path,
                "watermark": row["after"],
                "messages": store.lines.read(agent, number).messages,
                "compact_state": row["compact"],
                "context_cutoff_event_id": row.get("cutoff", 0),
            }
        )
    line = store.lines.read(agent)
    # Before its first turn ended, KT had saved no conversation.
    is_behind = line.row["after"] < store.agent_max_event_id(agent)
    return records[::-1], None if is_behind and not records else line.messages


def store_whole(
    path: str | Path, version: int = 3, change: Change = lambda messages: messages
) -> None:
    """Rewrite the closed v4 file at ``path`` as a v2 or v3 one.

    ``change`` is applied to every saved list of messages.
    """
    store = SessionStore(path)
    try:
        saved = {name: _saved(store, name) for name in saved_agents(store)}
        events = list(store.events.items())
        store.messages.clear()
        store.meta["format_version"] = version
    finally:
        store.close(update_status=False)
    store = SessionStore(path)
    try:
        assert store.conversation.segments is None
        if version < 3:
            store.events.put_many(events)
            store.event_paths.clear()
        for name, (records, latest) in saved.items():
            records = [{**one, "messages": change(one["messages"])} for one in records]
            _write(store, name, records)
            if latest is not None:
                store.conversation[name] = change(latest)
    finally:
        store.close(update_status=False)


def _write(store: SessionStore, agent: str, records: list[dict[str, Any]]) -> None:
    store.state[f"{agent}:branch_snapshots"] = records
    if not records:
        return
    newest = records[-1]
    *parents, (turn, branch) = newest["path"]
    store.state.update(
        {
            f"{agent}:snapshot_event_id": newest["watermark"],
            f"{agent}:snapshot_branch": {
                "turn_index": turn,
                "branch_id": branch,
                "parent_branch_path": parents,
                "context_cutoff_event_id": newest["context_cutoff_event_id"],
            },
        }
    )
