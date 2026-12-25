"""Store independent conversation checkpoints for diverging branch lineages."""

import math
from copy import deepcopy
from dataclasses import dataclass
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
    parents = _path(tag.get("parent_branch_path") or [])
    return (
        _path([*parents, [tag.get("turn_index"), tag.get("branch_id")]])
        if parents is not None
        else None
    )


def snapshot_tag(agent: Any) -> dict:
    """Capture the branch identity of a live conversation."""
    return {
        "turn_index": getattr(agent, "_turn_index", None),
        "branch_id": getattr(agent, "_branch_id", None),
        "parent_branch_path": deepcopy(getattr(agent, "_parent_branch_path", None)),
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
    """Every agent with a saved conversation, or with checkpoints ever recorded."""
    if (segments := _segments(store)) is not None:
        return segments.agents()
    names = [key_text(key) for key in scan_keys(store.conversation)]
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
    if (segments := _segments(store)) is not None:
        return segments.unreadable(agent)
    table = getattr(store, "conversation", None)
    whole = table.damaged() if isinstance(table, ConversationTable) else set()
    records = f"{agent}{_RECORDS}"
    found = [f"conversation:{agent}"] if agent in whole else []
    if records in getattr(getattr(store, "state", None), "damaged", ()):
        found.append(records)
    return found


def clear_checkpoints(store: Any, agent: str) -> None:
    """Record that ``agent`` has no branch checkpoint."""
    if (segments := _segments(store)) is not None:
        segments.save(agent, None)
        return
    store.state[f"{agent}{_RECORDS}"] = []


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


def forget_checkpoints(state: Any, conversation: Any, agent: str) -> None:
    """Delete every checkpoint row of ``agent``, the latest conversation included."""
    for suffix in CHECKPOINT_STATE:
        if f"{agent}:{suffix}" in state:
            state.delete(f"{agent}:{suffix}")
    conversation.delete(agent)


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


def load_branch_snapshot(
    store: Any, agent: str, branch_view: dict[int, int]
) -> dict | None:
    """Select the deepest checkpoint on an explicitly resolved lineage."""
    target = _path(sorted(branch_view.items()))
    if not target:
        return None
    candidates = [
        record
        for record in load_records(store, agent)
        if target[: len(record["path"])] == record["path"]
    ]
    return max(
        candidates,
        key=lambda record: (len(record["path"]), record["watermark"]),
        default=None,
    )


def _keep_checkpoint(old: list, new: list, preserve_other_paths: bool) -> bool:
    if preserve_other_paths:
        return old != new
    shared = min(len(old), len(new))
    return old[:shared] != new[:shared]


def save_branch_snapshot(
    store: Any,
    agent: str,
    messages: list[dict],
    *,
    branch: dict | None,
    watermark: int,
    compact_state: dict | None = None,
    preserve_other_paths: bool = False,
) -> list[dict]:
    """Write one coherent checkpoint and maintain the legacy latest mirrors.

    Returns the detached messages it wrote.
    """
    store._resume_candidate = None
    store._resume_point = None
    path = branch_path(branch) if type(watermark) is int and watermark >= 0 else None
    if (segments := _segments(store)) is not None:
        _save_segments(
            store,
            segments,
            agent,
            messages,
            path=path,
            branch=branch,
            watermark=watermark,
            compact_state=compact_state,
            preserve_other_paths=preserve_other_paths,
        )
        return segments.written(agent)
    saved = deepcopy(messages)
    if path:
        records = [
            record
            for record in load_records(store, agent)
            if _keep_checkpoint(record["path"], path, preserve_other_paths)
        ]
        state = compact_state or {"compact_count": 0, "last_compact_time": 0.0}
        records.append(
            {"path": path, "messages": saved, **_marks(branch, watermark, state)}
        )
        store.state.update(
            {
                f"{agent}{_RECORDS}": records,
                **_checkpoint_marks(agent, branch, state),
            }
        )
    else:
        clear_checkpoints(store, agent)
        store.state.pop(f"{agent}:snapshot_branch", None)
    store.conversation[agent] = deepcopy(messages)
    store.state[f"{agent}:snapshot_event_id"] = watermark
    return saved


def _marks(branch: dict, watermark: int, state: dict) -> dict[str, Any]:
    """What a checkpoint records besides its path and messages."""
    return {
        "watermark": watermark,
        "compact_state": deepcopy(state),
        "context_cutoff_event_id": branch.get("context_cutoff_event_id", 0),
    }


def _save_segments(
    store: Any,
    segments: Segments,
    agent: str,
    messages: list[dict],
    *,
    path: list[list[int]] | None,
    branch: dict | None,
    watermark: int,
    compact_state: dict | None,
    preserve_other_paths: bool,
) -> None:
    """Write one checkpoint as segments, then the marks other readers look at."""
    if not path:
        segments.save(agent, messages, watermark=watermark)
        store.state.pop(f"{agent}:snapshot_branch", None)
        store.state[f"{agent}:snapshot_event_id"] = watermark
        return
    state = compact_state or {"compact_count": 0, "last_compact_time": 0.0}
    segments.save(
        agent,
        messages,
        path=path,
        keep=lambda old: _keep_checkpoint(old, path, preserve_other_paths),
        **_marks(branch, watermark, state),
    )
    store.state.update(
        {
            **_checkpoint_marks(agent, branch, state),
            f"{agent}:snapshot_event_id": watermark,
        }
    )


@dataclass(frozen=True, slots=True)
class SavedConversations:
    """All that is saved of one agent's conversation."""

    records: list[dict]
    latest: list[dict] | None
    # Whether checkpoints were ever recorded, and whether only unusable ones are left.
    recorded: bool
    damaged: bool

    @classmethod
    def of(cls, store: Any, agent: str) -> "SavedConversations":
        records = load_records(store, agent)
        latest = store.load_conversation(agent)
        if latest is None and records and unreadable_rows(store, agent):
            if _segments(store) is None:
                # Whole rows: the last checkpoint was written with the conversation.
                latest = records[-1]["messages"]
        return cls(
            records,
            latest,
            records_checkpoints(store, agent),
            not records and holds_checkpoints(store, agent),
        )

    def write(self, store: Any, agent: str) -> None:
        """Make this all that ``store`` has saved of ``agent``'s conversation."""
        if (segments := _segments(store)) is not None:
            self.write_segments(segments, agent)
            return
        store.state[f"{agent}{_RECORDS}"] = self.records
        if self.latest is None:
            store.conversation.delete(agent)
        else:
            store.conversation[agent] = self.latest

    def write_segments(self, segments: Segments, agent: str) -> None:
        """``write`` into segments that are not a store's own yet."""
        segments.remove(agent)
        for record in self.records:
            segments.save(agent, keep=_keep_all, **record)
        if not self.records or self.latest != self.records[-1]["messages"]:
            segments.save(
                agent,
                self.latest,
                keep=_keep_all,
                recorded=self.recorded,
                damaged=self.damaged,
            )


def _keep_all(path: list) -> bool:
    return True


def _checkpoint_marks(agent: str, branch: dict, state: dict) -> dict[str, Any]:
    return {
        f"{agent}:snapshot_branch": deepcopy(branch),
        f"{agent}:compact_count": state["compact_count"],
        f"{agent}:last_compact_time": state["last_compact_time"],
    }


@dataclass(frozen=True, slots=True)
class SavedCheckpoint:
    """What one agent's saved checkpoint holds, and how far its log had come."""

    messages: list[dict]
    branch: dict
    compact_state: dict
    sequence: int

    def holds(
        self, messages: list[dict], branch: dict | None, state: dict | None, seq: int
    ) -> bool:
        """Whether saving this state again would write the same conversation."""
        return (
            self.sequence == seq
            and self.branch == branch
            and self.compact_state == state
            and self.messages == messages
        )

    def renew(self, store: Any, agent: str, watermark: int) -> None:
        """Mark the saved checkpoint as taken at ``watermark``."""
        store._resume_candidate = None
        store._resume_point = None
        store.state.update(
            {
                **_checkpoint_marks(agent, self.branch, self.compact_state),
                f"{agent}:snapshot_event_id": watermark,
            }
        )


def save_agent_snapshot(
    store: Any,
    namespace: str,
    agent: Any,
    messages: list[dict],
    *,
    preserve_other_paths: bool = False,
) -> None:
    """Persist a quiescent history mutation without discarding sibling checkpoints."""
    saver = getattr(store, "save_branch_snapshot", None)
    if not callable(saver):
        store.save_conversation(namespace, messages)
        return
    watermark = store.max_event_id(namespace)
    if not any(message["role"] != "system" for message in messages):
        agent._context_cutoff_event_id = watermark
    state = (
        compact_state(getattr(agent, "compact_manager", None))
        if any(message["role"] != "system" for message in messages)
        else {"compact_count": 0, "last_compact_time": 0.0}
    )
    saver(
        namespace,
        messages,
        branch=snapshot_tag(agent),
        watermark=watermark,
        compact_state=state,
        **({"preserve_other_paths": True} if preserve_other_paths else {}),
    )
