"""Conversations saved in one piece, as KT did before a conversation had rows."""

from copy import deepcopy
from typing import Any

from kohakuterrarium.session.store.records.conversation.snapshot import (
    branch_path,
    load_records,
)

NOTHING_COMPACTED = {"compact_count": 0, "last_compact_time": 0.0}


def _follows(old: list, new: list) -> bool:
    """Whether the path ``new`` goes on from ``old``."""
    return new[: len(old)] == old


def save_checkpoint(
    store: Any,
    agent: str,
    messages: list[dict],
    *,
    branch: dict | None,
    watermark: int,
    compact_state: dict | None = None,
    preserve_other_paths: bool = False,
) -> None:
    """Save ``messages`` as the newest conversation of ``agent`` and of its branch."""
    path = branch_path(branch)
    state = compact_state or NOTHING_COMPACTED
    row: dict[str, Any] = {"watermark": watermark}
    if path:
        cutoff = branch.get("context_cutoff_event_id") or 0
        row |= {"compact_state": state, "context_cutoff_event_id": cutoff}
    marks = {f"{agent}:snapshot_event_id": watermark}
    if path:
        marks[f"{agent}:snapshot_branch"] = deepcopy(branch)
        marks[f"{agent}:compact_count"] = state["compact_count"]
        marks[f"{agent}:last_compact_time"] = state["last_compact_time"]
    if store.conversation.segments is None:
        kept = store.state.get(f"{agent}:branch_snapshots") or []
        kept = [
            one
            for one in kept
            if path and (preserve_other_paths or not _follows(one["path"], path))
        ]
        new = [{**row, "path": path, "messages": deepcopy(messages)}] if path else []
        store.state[f"{agent}:branch_snapshots"] = [*kept, *new]
        store.conversation[agent] = messages
    else:
        _save_in_pieces(store, agent, messages, path, row, preserve_other_paths)
    if not path:
        store.state.pop(f"{agent}:snapshot_branch", None)
    store.state.update(marks)


def _save_in_pieces(
    store: Any,
    agent: str,
    messages: list[dict] | None,
    path: list | None,
    marks: dict[str, Any],
    preserve_other_paths: bool = False,
) -> None:
    rows = store.conversation.segments.rows(agent)
    keys = [key.decode() for key in store.messages.keys(prefix=f"r:{agent}:")]
    slots = [int(key.rpartition(":")[2]) for key in keys]
    for key in keys:
        old = store.messages[key]
        if isinstance(old, dict) and (
            old["path"] is None
            or not path
            or not preserve_other_paths
            and _follows(old["path"], path)
        ):
            store.messages[key] = b""
    store.messages[f"r:{agent}:{max(slots, default=-1) + 1:06d}"] = {
        "path": path,
        "at": max((row["at"] for row in rows), default=0) + 1,
        "held": messages is not None,
        "parts": [deepcopy(messages or [])],
        "count": len(messages or []),
        **marks,
    }


def save_whole(store: Any, agent: str, messages: list[dict]) -> None:
    """Save ``messages`` as KT did before there were checkpoints of branches."""
    if store.conversation.segments is None:
        store.conversation[agent] = messages
    else:
        _save_in_pieces(store, agent, messages, None, {"recorded": False})


def load_checkpoint(store: Any, agent: str, view: dict[int, int]) -> dict | None:
    """The deepest checkpoint on the branch ``view``."""
    target = [list(pair) for pair in sorted(view.items())]
    return max(
        (one for one in load_records(store, agent) if _follows(one["path"], target)),
        key=lambda one: (len(one["path"]), one["watermark"]),
        default=None,
    )
