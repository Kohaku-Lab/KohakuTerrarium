"""The conversation that a file without rows goes on with."""

from typing import Any, NamedTuple

from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.session.conversation.chosen import load_persisted_branch_view
from kohakuterrarium.session.conversation.replayed import replayed_compact_state
from kohakuterrarium.session.history.replay import (
    index_parent_paths,
    resolve_selected_branches,
)
from kohakuterrarium.session.history.settled import (
    replay_with_settled_tools,
    snapshot_needs_settled_tool_replay,
)
from kohakuterrarium.session.conversation.older.tagging import (
    backfill_turn_metadata,
    prepare_saved_snapshot,
    replayed_messages_for,
    snapshot_has_turn_metadata,
    snapshot_mismatches_path,
)
from kohakuterrarium.session.store.records.conversation.snapshot import (
    holds_checkpoints,
    records_checkpoints,
    saved_as_a_whole,
    saved_through,
)

logger = get_logger(__name__)


def last_conversation(
    store: Any, name: str, events: list[dict], records: list[dict]
) -> dict[str, Any] | None:
    """The conversation of ``name`` as the log and what was saved beside it tell it, on
    the branch that is chosen; None when nothing was said.

    ``records`` are its checkpoints.
    """
    chosen = load_persisted_branch_view(store, name)
    view = resolve_selected_branches(events, index_parent_paths(events), chosen)
    prepared = prepare_saved_snapshot(
        store, name, events, selected=view, records=records
    )
    messages = _final_messages(store, name, events, prepared, view)
    if not messages:
        if not any(event.get("type") == "context_cleared" for event in events):
            return None
        # Its turns go on all the same.
        messages = []
    return {
        "selected": view,
        "compact_state": _compact_state(store, name, messages, view, records),
        "context_cutoff_event_id": 0,
        **(prepared or {}),
        "messages": messages,
    }


def _compact_state(
    store: Any,
    name: str,
    messages: list[dict],
    view: dict[int, int],
    records: list[dict],
) -> dict[str, Any]:
    if records_checkpoints(store, name):
        view = {turn: branch for turn, branch in view.items() if turn > 0}
        for one in reversed(records):
            kept = one["messages"]
            if dict(one["path"]) == view and kept == messages[: len(kept)]:
                return one["compact_state"]
        return replayed_compact_state(messages)
    return {
        "compact_count": store.state.get(f"{name}:compact_count", 0),
        "last_compact_time": store.state.get(f"{name}:last_compact_time", 0.0),
    }


class _LoadedConversation(NamedTuple):
    """Conversation messages and the source of a complete branch replay."""

    messages: list[dict] | None
    full_replay: bool = False
    branch_view: dict[int, int] | None = None


def _unread_events(store: Any, agent_name: str, log: list[dict] | None = None) -> int:
    """How many rows of the log are damaged; ``log`` is what was read of it."""
    if log is None:
        log = store.get_events(agent_name)
    end = store.event_sequence(agent_name)
    return len(store.event_seqs(agent_name, 0, end)) - len(log)


def _load_conversation_result(
    store: Any,
    agent_name: str,
    events: list[dict],
    prepared: dict | None,
) -> _LoadedConversation:
    """Load messages with full-replay provenance for this restoration."""
    snapshot = saved_as_a_whole(store, agent_name)
    if prepared:
        return _LoadedConversation(prepared["messages"])
    try:
        if holds_checkpoints(store, agent_name):
            branch_view = (
                load_persisted_branch_view(store, agent_name) if events else None
            )
            replayed = replayed_messages_for(
                store, agent_name, events, branch_view=branch_view
            )
            # A conversation that was emptied stays empty; one whose events are
            # damaged is what was saved of it.
            if replayed or snapshot is None or not _unread_events(store, agent_name):
                return _LoadedConversation(replayed, bool(replayed), branch_view)
    except (KeyError, TypeError, AttributeError):
        pass
    if not events:
        return _LoadedConversation(snapshot)
    last_event_id = 0
    for evt in events:
        eid = evt.get("event_id")
        if isinstance(eid, int) and eid > last_event_id:
            last_event_id = eid
    try:
        cached_up_to = saved_through(store, agent_name)
    except (KeyError, TypeError):
        cached_up_to = None
    if snapshot is not None and isinstance(cached_up_to, int):
        if cached_up_to >= last_event_id:
            if snapshot_has_turn_metadata(snapshot):
                return _LoadedConversation(snapshot)
            logger.info(
                "Legacy snapshot lacks turn metadata — backfill", agent=agent_name
            )
            return _LoadedConversation(backfill_turn_metadata(snapshot, events))
        # Compaction exists only in the snapshot, so replay just its normalized tail.
        tail = [
            evt
            for evt in events
            if isinstance(evt.get("event_id"), int) and evt["event_id"] > cached_up_to
        ]
        # New post-snapshot forks require full replay rather than tail appending.
        pre_pairs = {
            (evt.get("turn_index"), evt.get("branch_id"))
            for evt in events
            if isinstance(evt.get("event_id"), int) and evt["event_id"] <= cached_up_to
        }
        tail_has_forks = any(
            isinstance(evt.get("branch_id"), int)
            and evt["branch_id"] > 1
            and (evt.get("turn_index"), evt["branch_id"]) not in pre_pairs
            for evt in tail
        )
        if not tail_has_forks:
            appended = replay_with_settled_tools(
                tail,
                branch_view=load_persisted_branch_view(store, agent_name),
                include_metadata=True,
                resumable=True,
            )
            # Backfill legacy snapshot metadata from pre-watermark events only.
            base = snapshot
            if not snapshot_has_turn_metadata(snapshot):
                pre_events = [
                    evt
                    for evt in events
                    if isinstance(evt.get("event_id"), int)
                    and evt["event_id"] <= cached_up_to
                ]
                base = backfill_turn_metadata(snapshot, pre_events)
            logger.info(
                "Resume appended post-snapshot tail",
                agent=agent_name,
                snapshot_event_id=cached_up_to,
                last_event_id=last_event_id,
                appended=len(appended),
            )
            return _LoadedConversation(list(base) + appended)
        logger.info(
            "Post-snapshot tail contains branch forks — full replay",
            agent=agent_name,
            snapshot_event_id=cached_up_to,
        )
    if snapshot is not None and cached_up_to is None:
        if snapshot_has_turn_metadata(snapshot):
            return _LoadedConversation(snapshot)
        logger.info("Legacy snapshot lacks turn metadata — backfill", agent=agent_name)
        return _LoadedConversation(backfill_turn_metadata(snapshot, events))
    branch_view = load_persisted_branch_view(store, agent_name)
    replayed = replay_with_settled_tools(
        events, branch_view=branch_view, include_metadata=True, resumable=True
    )
    if replayed:
        logger.info(
            "Resume rebuilt conversation via replay",
            agent=agent_name,
            snapshot_event_id=cached_up_to,
            last_event_id=last_event_id,
            messages=len(replayed),
        )
        return _LoadedConversation(replayed, True, branch_view)
    return _LoadedConversation(snapshot)


def _final_messages(
    store: Any,
    namespace: str,
    events: list[dict],
    prepared: dict | None,
    selected: dict[int, int],
) -> list[dict] | None:
    """Load the selected branch, including any replay needed after the snapshot."""
    loaded = _load_conversation_result(store, namespace, events, prepared)
    if prepared is not None:
        return loaded.messages
    persisted = load_persisted_branch_view(store, namespace)
    replay_view = persisted if events else None
    if loaded.full_replay and loaded.branch_view == replay_view:
        return loaded.messages
    if not (
        snapshot_mismatches_path(store, namespace, sorted(selected.items()))
        or snapshot_needs_settled_tool_replay(
            events, persisted, snapshot=loaded.messages
        )
    ):
        return loaded.messages
    return (
        replayed_messages_for(store, namespace, events, branch_view=replay_view)
        or loaded.messages
    )


__all__ = ["last_conversation"]
