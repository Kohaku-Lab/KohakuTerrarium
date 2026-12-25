"""The saved conversations a fork takes along, cut where the fork begins.

A saved conversation spares the replay of the log, and in a log without ``job_told``
events it is all that says how the results of jobs were told to the model.
"""

from typing import Any

from kohakuterrarium.core.compact.branch import compact_source_path_from_event
from kohakuterrarium.session.store.events.digest import REWOUND_EVENT
from kohakuterrarium.session.store.records.conversation.snapshot import load_records

_REWRITES = frozenset(
    {"compact_complete", "compact_replace", "context_cleared", REWOUND_EVENT}
)
# Events that add nothing to a conversation.
_SILENT = frozenset(
    {
        "assistant_reasoning",
        "cache_stats",
        "compact_decision",
        "compact_skipped",
        "compact_start",
        "file_note",
        "plugin_hook_timing",
        "processing_complete",
        "processing_end",
        "processing_start",
        "scratchpad_write",
        "subagent_token_usage",
        "subagent_tool",
        "token_usage",
        "turn_token_usage",
    }
)


def carry_checkpoints(
    source: Any, dest: Any, agent: str, through: int, *, name: str = ""
) -> None:
    """Save in ``dest`` what the checkpoints of ``agent`` hold up to event ``through``.

    They are those of ``name`` there, if given. What a checkpoint does not hold of a turn
    is replayed from the log.
    """
    records = load_records(source, agent)
    events: list[dict] = []
    if any(record["watermark"] > through for record in records):
        events = source.get_events(agent)
    kept = [
        record if record["watermark"] <= through else _cut(record, events, through)
        for record in records
    ]
    for record in sorted(filter(None, kept), key=lambda item: item["watermark"]):
        *parents, (turn, branch) = record["path"]
        dest.save_branch_snapshot(
            name or agent,
            record["messages"],
            branch={
                "turn_index": turn,
                "branch_id": branch,
                "parent_branch_path": parents,
                "context_cutoff_event_id": record.get("context_cutoff_event_id", 0),
            },
            watermark=record["watermark"],
            compact_state=record["compact_state"],
            preserve_other_paths=True,
        )


def _cut(record: dict, events: list[dict], through: int) -> dict | None:
    """``record`` without the turns that went on after ``through``, if it can be told."""
    path = {turn: branch for turn, branch in record["path"]}
    own, later = [], []
    for event in events:
        turn, kind = event.get("turn_index"), event["type"]
        after = through < event["event_id"] <= record["watermark"]
        if turn is not None and event.get("branch_id") != path.get(turn):
            continue
        if after and kind in _REWRITES:
            return None
        if turn not in path:
            continue
        own.append(event)
        if after and kind not in _SILENT and not kind.startswith("activity:"):
            later.append(event)
    if not later:
        return {**record, "watermark": through}
    first = min(event["turn_index"] for event in later)
    messages = _before(record["messages"], first)
    known = [
        event["event_id"]
        for event in own
        if event["event_id"] <= through and event["turn_index"] < first
    ]
    if not messages or not known:
        return None
    return {
        **record,
        "messages": messages,
        "path": [pair for pair in record["path"] if pair[0] < first],
        "watermark": max(known),
    }


def _before(messages: list[dict], first: int) -> list[dict] | None:
    """The messages before turn ``first``; None if its beginning cannot be told."""
    marks = [message.get("metadata") or {} for message in messages]
    begins = next(
        (
            at
            for at, mark in enumerate(marks)
            if messages[at]["role"] == "user"
            and isinstance(turn := mark.get("turn_index"), int)
            and turn >= first
        ),
        0,
    )
    if not begins or messages[begins - 1]["role"] not in ("assistant", "tool"):
        return None
    for mark in marks[:begins]:
        inputs = compact_source_path_from_event(mark)
        if mark.get("compact_summary") and (
            not inputs or max(turn for turn, _ in inputs) >= first
        ):
            return None
    return messages[:begins]


__all__ = ["carry_checkpoints"]
