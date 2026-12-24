"""Restore persisted prefixes for canonical user-message mutations."""

from copy import deepcopy
from typing import Any, Protocol

from kohakuterrarium.core.agent.history.message_history import (
    replay_with_settled_tools,
    snapshot_needs_settled_tool_replay,
)
from kohakuterrarium.core.compact.branch import compact_rule_from_event
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.locator import (
    is_summary_message,
    is_user_turn_message,
)
from kohakuterrarium.core.conversation.source import (
    PreparedHistorySource,
    copy_conversation,
)
from kohakuterrarium.core.conversation.snapshot import (
    prepare_snapshot,
    replayed_compact_state,
)
from kohakuterrarium.llm.message import dicts_to_messages
from kohakuterrarium.session.history.prefix_window import (
    check_stand_ins,
    refuse_stand_ins,
)
from kohakuterrarium.session.history.replay import (
    compact_covered_event_ids,
    normalize_tool_call_events,
    replay_conversation,
)
from kohakuterrarium.session.history.subagent_calls import as_function_calls
from kohakuterrarium.session.history.raw import (
    RawHistoryPrefix,
    UserMessageSelector,
    select_raw_history_prefix,
)


class RawHistoryAgent(Protocol):
    session_store: Any
    config: Any
    controller: Any
    _turn_index: int
    _branch_id: int
    _parent_branch_path: list[tuple[int, int]]


def raw_target_content(
    agent: RawHistoryAgent,
    target: UserMessageSelector,
    *,
    branch_view: dict[int, int] | None = None,
):
    """Read canonical target content without changing agent state."""
    if agent.session_store is None:
        raise ValueError("raw persisted history is unavailable")
    store, name = agent.session_store, agent.config.name
    found = [
        event
        for event in store.user_message_events(
            name, target.turn_index, target.branch_id
        )
        if event.get("event_id") == target.event_id
    ]
    # Without the message itself, the whole log says why it cannot be used.
    prefix = select_raw_history_prefix(
        found if len(found) == 1 else store.get_events(name),
        selector=target,
        branch_view=branch_view,
        copy=False,
    )
    return prefix.target.get("content", "")


def _accepted_native_prefix(
    agent: RawHistoryAgent,
    prefix: RawHistoryPrefix,
    events: list[dict],
    source: PreparedHistorySource | None = None,
) -> Conversation | None:
    """Detach accepted context when every retained summary predates the target."""
    target = prefix.target
    turn, branch, event_id = (
        target["turn_index"],
        target["branch_id"],
        target["event_id"],
    )
    source = source or PreparedHistorySource.capture(agent)
    if source.cutoff >= event_id:
        return None
    if {t: b for t, b in source.view.items() if t <= turn} != {
        t: b for t, b in prefix.branch_view.items() if t <= turn
    }:
        return None
    if (
        sum(
            event.get("type") == "user_message"
            and event.get("turn_index") == turn
            and event.get("branch_id") == branch
            for event in events
        )
        != 1
    ):
        return None
    conversation = source.conversation
    messages = conversation.get_messages()
    matches = [
        i
        for i, message in enumerate(messages)
        if is_user_turn_message(message)
        and message.metadata.get("turn_index") == turn
        and message.metadata.get("branch_id") == branch
    ]
    if len(matches) != 1:
        return None
    index = matches[0]
    summaries = [message for message in messages[:index] if is_summary_message(message)]
    if not summaries:
        return None
    for summary in summaries:
        completions = [
            event
            for event in events
            if event.get("type") == "compact_complete"
            and type(event.get("round")) is int
            and event["round"] > 0
            and isinstance(event.get("summary"), str)
            and summary.content
            == (
                f"[Previous context summary (compact round {event['round']})]"
                f"\n\n{event['summary']}"
            )
            and all(
                key in summary.metadata
                and key in event
                and summary.metadata[key] == event[key]
                for key in ("compact_source_path", "compact_result_event_ids")
            )
        ]
        if len(completions) != 1 or completions[0]["event_id"] >= event_id:
            return None
    detached = deepcopy(conversation)
    detached.config = conversation.config
    detached.truncate_from(index + 1)
    return detached


def _native_source(
    native: Conversation,
    target: UserMessageSelector,
    prefix: RawHistoryPrefix,
    source: PreparedHistorySource,
) -> PreparedHistorySource:
    return PreparedHistorySource(
        native,
        target.turn_index,
        target.branch_id,
        _parent_of(prefix, target),
        source.cutoff,
        deepcopy(source.compact_state),
    )


def _parent_of(
    prefix: RawHistoryPrefix, target: UserMessageSelector
) -> tuple[tuple[int, int], ...]:
    return tuple(
        (turn, branch)
        for turn, branch in prefix.branch_view.items()
        if 0 < turn < target.turn_index and branch > 0
    )


def prepare_held_prefix(
    agent: RawHistoryAgent,
    target: UserMessageSelector,
    *,
    branch_view: dict[int, int] | None = None,
    source: PreparedHistorySource,
) -> PreparedHistorySource | None:
    """The canonical prefix while the conversation of ``source`` still holds the target.

    Reads the target and the summaries through the index of the log. ``None``
    says that only the whole log can answer.
    """
    store, name = agent.session_store, agent.config.name
    digest_of = getattr(store, "event_digest", None)
    if not callable(digest_of):
        return None
    digest = digest_of(name)
    with store.digest_lock:
        if not (digest.regular and digest.complete):
            return None
        summary_seqs = digest.summaries_below()
    targets = store.user_message_events(name, target.turn_index, target.branch_id)
    if [event.get("event_id") for event in targets] != [target.event_id]:
        return None
    summaries = store.get_events_at_seqs(name, summary_seqs).values()
    events = sorted([*summaries, *targets], key=lambda event: event["event_id"])
    prefix = select_raw_history_prefix(
        events, selector=target, branch_view=branch_view, copy=False
    )
    native = _accepted_native_prefix(agent, prefix, events, source)
    return None if native is None else _native_source(native, target, prefix, source)


def shown_message(
    agent: RawHistoryAgent, turn_index: int, branch_view: dict[int, int]
) -> tuple[UserMessageSelector, dict[int, int]] | None:
    """The message of ``turn_index`` that ``branch_view`` shows, and all it shows.

    ``None`` when the index of the log cannot tell.
    """
    store, name = agent.session_store, agent.config.name
    digest_of = getattr(store, "event_digest", None)
    if not callable(digest_of):
        return None
    digest = digest_of(name)
    with store.digest_lock:
        if not (digest.regular and digest.complete):
            return None
        shown = digest.select(branch_view)
    if turn_index not in shown:
        return None
    said = store.user_message_events(name, turn_index, shown[turn_index])
    if len(said) != 1:
        return None
    named = UserMessageSelector(said[0]["event_id"], turn_index, shown[turn_index])
    return named, shown


def prepare_raw_prefix_for_target(
    agent: RawHistoryAgent,
    target: UserMessageSelector,
    *,
    branch_view: dict[int, int] | None = None,
    source: PreparedHistorySource | None = None,
    events: list[dict] | None = None,
    records: list[dict] | None = None,
) -> PreparedHistorySource:
    """Prepare a detached canonical prefix without adopting history state.

    ``events`` and ``records`` are the agent's log, or the window of it that
    ends with the target, and its checkpoints, for a caller that has read them.
    """
    if agent.session_store is None:
        raise ValueError("raw persisted history is unavailable")
    source = source or PreparedHistorySource.capture(agent)
    current_conversation = source.conversation
    all_events = (
        list(agent.session_store.get_events(agent.config.name))
        if events is None
        else events
    )
    prefix = select_raw_history_prefix(
        all_events,
        selector=target,
        branch_view=branch_view,
        copy=False,
    )
    native = _accepted_native_prefix(agent, prefix, all_events, source)
    if native is not None:
        return _native_source(native, target, prefix, source)
    target_path: set[tuple[int, int]] = {
        (turn, branch)
        for turn, branch in prefix.branch_view.items()
        if turn < prefix.target.get("turn_index")
    }
    reusable_compacts = [
        evt
        for evt in all_events
        if (rule := compact_rule_from_event(evt)) is not None
        and (inputs := rule.inputs()) is not None
        and inputs.issubset(target_path)
    ]
    raw_events = [
        event
        for event in prefix.events
        if event.get("type")
        not in {
            "compact_replace",
            "compact_complete",
            "conversation_snapshot",
        }
    ]
    raw_events.extend(reusable_compacts)
    raw_events.append(prefix.target)
    # A covering compact can carry an event_id larger than the target's;
    # restore stream order so replay sees a monotonic event stream (its
    # pending-summary flush/drop logic assumes one).
    raw_events.sort(key=lambda evt: evt.get("event_id", 0))
    raw_events = as_function_calls(raw_events)
    prepared = prepare_snapshot(
        agent.session_store,
        agent.config.name,
        all_events,
        prefix.branch_view,
        replay=refuse_stand_ins(replay_with_settled_tools),
        needs_replay=snapshot_needs_settled_tool_replay,
        before_turn=target.turn_index,
        records=records,
    )
    if prepared is None:
        check_stand_ins(raw_events, prefix.branch_view)
    messages = (
        prepared["messages"]
        + replay_conversation([prefix.target], include_metadata=True)
        if prepared
        else replay_conversation(
            normalize_tool_call_events(
                raw_events,
                covered_event_ids=compact_covered_event_ids(
                    raw_events, prefix.branch_view
                ),
            ),
            branch_view=prefix.branch_view,
            include_metadata=True,
            as_told=True,
        )
    )
    persisted_messages = dicts_to_messages(messages)
    for raw_message, message in zip(messages, persisted_messages):
        metadata = raw_message.get("metadata")
        if isinstance(metadata, dict):
            message.metadata = deepcopy(metadata)
    current_system = [
        deepcopy(message)
        for message in current_conversation.get_messages()
        if message.role == "system"
    ]
    if current_system:
        persisted_messages = [
            *current_system,
            *(message for message in persisted_messages if message.role != "system"),
        ]
    conversation = Conversation(current_conversation.config)
    for message in persisted_messages:
        conversation.append_message(message)
    return PreparedHistorySource(
        copy_conversation(conversation),
        target.turn_index,
        target.branch_id,
        _parent_of(prefix, target),
        prepared.get("context_cutoff_event_id", 0) if prepared is not None else 0,
        deepcopy(
            prepared["compact_state"] if prepared else replayed_compact_state(messages)
        ),
    )


def reload_raw_prefix_for_target(
    agent: RawHistoryAgent,
    target: UserMessageSelector,
    *,
    branch_view: dict[int, int] | None = None,
) -> None:
    """Prepare and adopt the prefix for an existing canonical target."""
    prepare_raw_prefix_for_target(agent, target, branch_view=branch_view).adopt(
        agent, preserve_identity=False
    )
