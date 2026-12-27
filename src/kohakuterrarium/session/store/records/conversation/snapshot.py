"""Read the conversations that an earlier KT saved in one piece: checkpoints of branches."""

import json
import math
from copy import deepcopy
from typing import Any

from kohakuterrarium.core.conversation.slips import loaded_messages
from kohakuterrarium.core.memory.team.board import ROW_PREFIX
from kohakuterrarium.session.store.records.conversation.segments import Segments
from kohakuterrarium.session.store.records.conversation.storage import ConversationTable
from kohakuterrarium.session.vault.io import key_text, scan_keys

_RECORDS = ":branch_snapshots"
# State saved with a checkpoint under ``<agent>:<suffix>``, besides its counters.
CHECKPOINT_STATE = ("snapshot_event_id", "snapshot_branch", "branch_snapshots")


def _path(raw: Any) -> list[list[int]] | None:
    if not isinstance(raw, (list, tuple)):
        return None
    out = []
    for pair in raw:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            return None
        if any(type(value) is not int or value <= 0 for value in pair):
            return None
        if out and pair[0] <= out[-1][0]:
            return None
        out.append(list(pair))
    return out


def branch_path(tag: Any) -> list[list[int]] | None:
    """Decode a snapshot's complete parent lineage and current turn."""
    if not isinstance(tag, dict):
        return None
    parents = tag.get("parent_branch_path") or []
    if not isinstance(parents, (list, tuple)):
        return None
    return _path([*parents, [tag.get("turn_index"), tag.get("branch_id")]])


def snapshot_tag(agent: Any) -> dict:
    """Capture the branch identity of a live conversation."""
    parents = getattr(agent, "_parent_branch_path", None)
    return {
        "turn_index": getattr(agent, "_turn_index", None),
        "branch_id": getattr(agent, "_branch_id", None),
        "parent_branch_path": parents if parents is None else list(parents),
        "context_cutoff_event_id": getattr(agent, "_context_cutoff_event_id", 0),
    }


def compact_state(manager: Any) -> dict:
    """Capture the compact counters attached to a conversation."""
    return {
        "compact_count": getattr(manager, "_compact_count", 0),
        "last_compact_time": getattr(manager, "_last_compact_time", 0.0),
    }


def _segments(store: Any) -> Segments | None:
    """The segments of a store that keeps its conversations in them."""
    table = getattr(store, "conversation", None)
    return table.segments if isinstance(table, ConversationTable) else None


def is_checkpoint_key(key: str) -> bool:
    """Whether a state key belongs to some agent's checkpoints."""
    named = ":" in key and not key.startswith(ROW_PREFIX)
    return named and key.rpartition(":")[2] in CHECKPOINT_STATE


def is_records_key(key: str) -> bool:
    """Whether a state key holds an agent's whole checkpoints."""
    # A note of the team may have any name.
    return key.endswith(_RECORDS) and not key.startswith(ROW_PREFIX)


def saved_agents(store: Any) -> list[str]:
    """Every agent of whose conversation something is saved, in rows or in one piece."""
    return list(dict.fromkeys([*store.lines.agents(), *_saved_as_a_whole(store)]))


def _saved_as_a_whole(store: Any) -> list[str]:
    if (segments := _segments(store)) is not None:
        return segments.agents()
    names = store.conversation.whole_agents()
    keys = map(key_text, scan_keys(store.state))
    names += [key.removesuffix(_RECORDS) for key in keys if is_records_key(key)]
    return list(dict.fromkeys(names))


def records_checkpoints(store: Any, agent: str) -> bool:
    """Whether checkpoints were ever recorded for ``agent``, though none may be left."""
    if (segments := _segments(store)) is not None:
        return any(row.get("recorded", True) for row in segments.rows(agent))
    return f"{agent}{_RECORDS}" in store.state


def holds_checkpoints(store: Any, agent: str) -> bool:
    """Whether a checkpoint of ``agent`` is saved, valid or not."""
    if (segments := _segments(store)) is not None:
        rows = segments.rows(agent)
        if segments.latest_is_lost(agent):
            return True
        return any(row["path"] is not None or row.get("damaged") for row in rows)
    return bool(store.state.get(f"{agent}{_RECORDS}") or unreadable_rows(store, agent))


def unreadable_rows(store: Any, agent: str) -> list[str]:
    """Names of the damaged rows met while ``agent``'s conversation was read."""
    messages = getattr(getattr(store, "messages", None), "damaged", ())
    lines = sorted(key for key in messages if key.rpartition(":")[0] == f"l:{agent}")
    return lines + _unreadable_whole(store, agent)


def _unreadable_whole(store: Any, agent: str) -> list[str]:
    if (segments := _segments(store)) is not None:
        return segments.unreadable(agent)
    table = getattr(store, "conversation", None)
    whole = table.damaged() if isinstance(table, ConversationTable) else set()
    records = f"{agent}{_RECORDS}"
    found = [f"conversation:{agent}"] if agent in whole else []
    if records in getattr(getattr(store, "state", None), "damaged", ()):
        found.append(records)
    return found


def saved_through(store: Any, agent: str) -> int | None:
    """The newest event that the latest saved conversation of ``agent`` holds.

    One without a branch says it itself, as the mark is written a moment later.
    """
    if (segments := _segments(store)) is not None:
        for row in segments.rows(agent)[-1:]:
            if row["path"] is None and type(row.get("watermark")) is int:
                return row["watermark"]
    mark = store.state.get(f"{agent}:snapshot_event_id")
    return mark if type(mark) is int else None


def forget_whole(state: Any, conversation: Any, agent: str) -> None:
    """Delete what was saved in one piece of the conversations of ``agent``."""
    for suffix in CHECKPOINT_STATE:
        if f"{agent}:{suffix}" in state:
            state.delete(f"{agent}:{suffix}")
    conversation.delete_whole(agent)


def forget_conversation(store: Any, agent: str) -> None:
    """Delete all that is saved of the conversation of ``agent`` beside its log."""
    forget_whole(store.state, store.conversation, agent)
    store.lines.remove(agent)


def _on_own_branch(messages: list[dict], branches: dict[int, int]) -> list[dict]:
    """Label the messages of a turn with the branch the checkpoint has it on.

    A message counts as part of the turn when one after it carries that branch.
    The user's message takes over the event id if the later one holds it.
    """
    later: dict[int, dict] = {}
    for message in reversed(messages):
        metadata = message.get("metadata")
        if message["role"] != "user" or not isinstance(metadata, dict):
            continue
        turn, branch = metadata.get("turn_index"), metadata.get("branch_id")
        if type(turn) is not int or turn not in branches:
            continue
        if branch == branches[turn]:
            later[turn] = metadata
        elif turn in later and type(branch) is int and branch > 0:
            metadata["branch_id"] = branches[turn]
            metadata.pop("event_id", None)
            if not metadata.get("kind") and later[turn].get("kind"):
                event_id = later[turn].pop("event_id", None)
                if event_id is not None:
                    metadata["event_id"] = event_id
            later[turn] = metadata
    return messages


def saved_as_a_whole(store: Any, agent: str) -> list[dict] | None:
    """The newest conversation of ``agent`` that was saved in one piece."""
    found = store.conversation.whole(agent)
    if isinstance(found, bytes):
        found = found.decode("utf-8", errors="replace")
    if isinstance(found, str):
        found = json.loads(found)
        if isinstance(found, dict):
            found = found.get("messages")
    return loaded_messages(found) if isinstance(found, list) else None


def load_records(store: Any, agent: str) -> list[dict]:
    """Return detached, structurally valid branch checkpoints."""
    segments = _segments(store)
    try:
        raw = (
            getattr(store, "state", {}).get(f"{agent}{_RECORDS}", [])
            if segments is None
            else segments.records(agent)
        )
    except (KeyError, TypeError, AttributeError):
        return []
    if not isinstance(raw, list):
        return []
    records = []
    for record in raw:
        if not isinstance(record, dict) or not _path(record.get("path")):
            continue
        watermark, messages, state = (
            record.get("watermark"),
            record.get("messages"),
            record.get("compact_state"),
        )
        if (
            type(watermark) is not int
            or watermark < 0
            or not isinstance(messages, list)
        ):
            continue
        if not all(
            isinstance(msg, dict)
            and msg.get("role") in {"system", "user", "assistant", "tool"}
            and "content" in msg
            for msg in messages
        ):
            continue
        if (
            not isinstance(state, dict)
            or type(state.get("compact_count")) is not int
            or state["compact_count"] < 0
        ):
            continue
        cutoff = record.get("context_cutoff_event_id", 0)
        if type(cutoff) is not int or not 0 <= cutoff <= watermark:
            continue
        timestamp = state.get("last_compact_time")
        if (
            type(timestamp) not in (int, float)
            or not math.isfinite(timestamp)
            or timestamp < 0
        ):
            continue
        # Segments were unpacked for this call alone.
        record = deepcopy(record) if segments is None else record
        record["messages"] = _on_own_branch(
            loaded_messages(record["messages"]), dict(record["path"])
        )
        records.append(record)
    return records
