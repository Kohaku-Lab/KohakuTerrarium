"""Store independent conversation checkpoints for diverging branch lineages."""

import math
from collections.abc import Iterable
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.conversation.slips import loaded_messages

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


def is_checkpoint_key(key: str) -> bool:
    """Whether a state key belongs to some agent's checkpoints."""
    return key.rpartition(":")[2] in CHECKPOINT_STATE and ":" in key


def checkpointed_agents(state_keys: Iterable[str]) -> list[str]:
    """The agents among ``state_keys`` whose checkpoints were ever recorded."""
    return [key.removesuffix(_RECORDS) for key in state_keys if key.endswith(_RECORDS)]


def records_checkpoints(store: Any, agent: str) -> bool:
    """Whether checkpoints were ever recorded for ``agent``, though none may be left."""
    return f"{agent}{_RECORDS}" in store.state


def holds_checkpoints(store: Any, agent: str) -> bool:
    """Whether a checkpoint of ``agent`` is saved, valid or not."""
    return bool(store.state.get(f"{agent}{_RECORDS}"))


def clear_checkpoints(store: Any, agent: str) -> None:
    """Record that ``agent`` has no branch checkpoint."""
    store.state[f"{agent}{_RECORDS}"] = []


def forget_checkpoints(state: Any, conversation: Any, agent: str) -> None:
    """Delete every checkpoint row of ``agent``, the latest conversation included."""
    for suffix in CHECKPOINT_STATE:
        if f"{agent}:{suffix}" in state:
            state.delete(f"{agent}:{suffix}")
    if agent in conversation:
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
    try:
        raw = getattr(store, "state", {}).get(f"{agent}{_RECORDS}", [])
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
        record = deepcopy(record)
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
    path = branch_path(branch)
    saved = deepcopy(messages)
    if path and type(watermark) is int and watermark >= 0:
        records = [
            record
            for record in load_records(store, agent)
            if _keep_checkpoint(record["path"], path, preserve_other_paths)
        ]
        state = compact_state or {"compact_count": 0, "last_compact_time": 0.0}
        records.append(
            {
                "path": path,
                "messages": saved,
                "watermark": watermark,
                "compact_state": deepcopy(state),
                "context_cutoff_event_id": branch.get("context_cutoff_event_id", 0),
            }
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
