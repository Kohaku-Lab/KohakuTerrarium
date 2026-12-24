"""The conversation as it was before the last answer of a turn."""

from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from kohakuterrarium.core.agent.history.carry import last_answer_start
from kohakuterrarium.core.agent.history.message_history import replay_with_settled_tools
from kohakuterrarium.core.agent.history.raw_history import (
    UserMessageSelector,
    prepare_raw_prefix_for_target,
)
from kohakuterrarium.core.agent.turn.inbound import JOINED_EVENTS
from kohakuterrarium.core.compact.branch import compact_source_path_from_event
from kohakuterrarium.core.compact.splice import REATTACHED
from kohakuterrarium.core.conversation.branch import build_branch_conversation
from kohakuterrarium.core.conversation.continuation import normalize_branch_view
from kohakuterrarium.core.conversation.locator import (
    is_answerable_message,
    is_summary_message,
)
from kohakuterrarium.core.conversation.snapshot import (
    replay_context,
    replayed_compact_state,
)
from kohakuterrarium.core.conversation.source import (
    PreparedHistorySource,
    copy_conversation,
)
from kohakuterrarium.errors import ConflictError
from kohakuterrarium.session.history.branch_paths import resolve_branch_view_strict
from kohakuterrarium.session.history.prefix_window import (
    read_prefix_window,
    refuse_stand_ins,
)
from kohakuterrarium.session.history.raw import select_raw_history_prefix
from kohakuterrarium.session.history.subagent_calls import as_function_calls
from kohakuterrarium.session.history.told import JOB_TOLD


def summary_tells_answer(
    messages: Sequence[Any], opening: int, turn_index: int
) -> bool:
    """Whether a summary holds the answer of ``turn_index`` that began at ``opening``.

    A question the compaction put back behind its summary was summarized with
    what followed it.
    """
    summaries = [i for i, message in enumerate(messages) if is_summary_message(message)]
    if not summaries:
        return False
    last = summaries[-1]
    if opening < last:
        return True
    if opening > last + 1:
        return False
    reattached = messages[last].metadata.get(REATTACHED)
    if reattached is None:
        told = compact_source_path_from_event(messages[last].metadata)
        return told is None or any(turn >= turn_index for turn, _ in told)
    return bool(reattached)


def _live_view(
    source: PreparedHistorySource,
    turn_index: int,
    branch_view: dict[int, int] | None,
    target: UserMessageSelector | None,
) -> dict[int, int] | None:
    """The live branches, when the named turn is on them; None otherwise."""
    chosen = normalize_branch_view(branch_view) or {}
    named = {t: b for t, b in chosen.items() if t <= turn_index}
    if target is not None:
        named[turn_index] = target.branch_id
    view = source.view
    if turn_index in view and all(view.get(t) == b for t, b in named.items()):
        return view
    return None


def held_turn(
    source: PreparedHistorySource,
    turn_index: int,
    branch_view: dict[int, int] | None = None,
    target: UserMessageSelector | None = None,
) -> PreparedHistorySource | None:
    """``source`` up to the end of ``turn_index``; None when it lacks that turn.

    ``branch_view`` and ``target`` name the branches it must hold.
    """
    view = _live_view(source, turn_index, branch_view, target)
    if view is None:
        return None
    messages = source.conversation.get_messages()
    if turn_index == source.turn_index:
        last = source.conversation.find_last_user_index()
        own = last >= 0 and messages[last].metadata.get("turn_index")
        return source if own in (None, turn_index) else None
    turns = [
        (index, message.metadata.get("turn_index"), message.metadata.get("branch_id"))
        for index, message in enumerate(messages)
        if is_answerable_message(message)
    ]
    if not any(pair == [turn_index, view[turn_index]] for _, *pair in turns):
        return None
    end = next(
        (i for i, turn, _ in turns if isinstance(turn, int) and turn > turn_index),
        None,
    )
    if end is None:
        return None
    conversation = copy_conversation(source.conversation)
    conversation.truncate_from(end)
    return _at_turn(replace(source, conversation=conversation), turn_index, view)


def _at_turn(
    source: PreparedHistorySource, turn_index: int, view: dict[int, int]
) -> PreparedHistorySource:
    """``source`` with ``turn_index`` of ``view`` as its last turn."""
    return replace(
        source,
        turn_index=turn_index,
        branch_id=view[turn_index],
        parent_path=tuple(
            (turn, branch)
            for turn, branch in sorted(view.items())
            if 0 < turn < turn_index and branch > 0
        ),
    )


def read_answer_window(
    agent: Any,
    source: PreparedHistorySource,
    turn_index: int,
    branch_view: dict[int, int] | None = None,
    target: UserMessageSelector | None = None,
) -> list[dict] | None:
    """The part of the log that :func:`prepare_recorded_turn` needs, if known."""
    store, name = agent.session_store, agent.config.name
    view = _live_view(source, turn_index, branch_view, target)
    if view is not None:
        said = store.user_message_events(name, turn_index, view[turn_index])
        if len(said) != 1:
            return None
        target = UserMessageSelector(said[0]["event_id"], turn_index, view[turn_index])
        branch_view = {t: b for t, b in view.items() if t <= turn_index}
    if target is None:
        return None
    return read_prefix_window(store, name, target, branch_view)


def prepare_recorded_turn(
    agent: Any,
    source: PreparedHistorySource,
    turn_index: int,
    branch_view: dict[int, int] | None,
    target: UserMessageSelector | None,
    *,
    events: list[dict] | None = None,
    records: list[dict] | None = None,
) -> PreparedHistorySource | None:
    """Read from the log what the model had before the last answer of any turn."""
    if events is None:
        events = list(agent.session_store.get_events(agent.config.name))
    view = _live_view(source, turn_index, branch_view, target)
    if view is None and target is not None:
        view = select_raw_history_prefix(
            events, selector=target, branch_view=branch_view, copy=False
        ).branch_view
    elif view is None:
        view = resolve_branch_view_strict(events, branch_view)
    pair = (turn_index, view.get(turn_index))
    question = next(
        (
            event["event_id"]
            for event in events
            if event.get("type") == "user_message"
            and (event.get("turn_index"), event.get("branch_id")) == pair
        ),
        None,
    )
    if question is None:
        return None
    # A context cleared after the question says nothing about that time.
    cutoff = source.cutoff if source.cutoff < question else 0
    return prepare_before_last_answer(
        agent,
        replace(_at_turn(source, turn_index, view), cutoff=cutoff),
        events=events,
        records=records,
    )


def prepare_before_last_answer(
    agent: Any,
    source: PreparedHistorySource,
    *,
    events: list[dict] | None = None,
    records: list[dict] | None = None,
) -> PreparedHistorySource:
    """Read from the log what the model had before its last answer of the turn.

    Messages that joined during that answer are part of it. ``events`` and
    ``records`` are the agent's log and checkpoints, for a caller that has them.
    """
    store = agent.session_store
    if store is None:
        raise ConflictError("Cannot reconstruct summarized history without a session")
    if events is None:
        events = list(store.get_events(agent.config.name))
    events = as_function_calls(events)
    view = source.view
    pair = (source.turn_index, source.branch_id)
    turn = [
        event
        for event in events
        if (
            (event.get("turn_index"), event.get("branch_id")) == pair
            if view
            else not event.get("turn_index")
        )
    ]
    questions = [event for event in turn if event.get("type") == "user_message"]
    start = last_answer_start(turn)
    if start is None:
        raise ConflictError("Cannot find the answer to generate again in the session")
    joined = {
        e["event_id"]
        for e in turn
        if e.get("type") in JOINED_EVENTS
        or _is(e, JOB_TOLD)
        and (e.get("ahead") or e["metadata"].get("delivered"))
    }
    calls = {_job(e) for e in events if _is(e, "tool_call") and e["event_id"] < start}
    before = [
        event
        for event in events
        if event.get("event_id", 0) < start
        or event.get("event_id") in joined
        or _is(event, "tool_result")
        and _job(event) in calls
    ]
    messages = replay_context(
        before, view, source.cutoff, None, refuse_stand_ins(replay_with_settled_tools)
    )
    if view and len(questions) == 1 and questions[0]["event_id"] > source.cutoff:
        question = questions[0]["event_id"]
        at = next(
            (
                index
                for index, message in enumerate(messages)
                if (message.get("metadata") or {}).get("event_id") == question
            ),
            None,
        )
        if at is not None:
            prefix = prepare_raw_prefix_for_target(
                agent,
                UserMessageSelector(question, *pair),
                branch_view=view,
                source=source,
                events=events,
                records=records,
            )
            rest = build_branch_conversation(source.conversation, messages[at + 1 :])
            for message in rest.get_messages():
                if message.role != "system":
                    prefix.conversation.append_message(message)
            return prefix
    return PreparedHistorySource(
        build_branch_conversation(source.conversation, messages),
        source.turn_index,
        source.branch_id,
        source.parent_path,
        source.cutoff,
        replayed_compact_state(messages),
    )


def _is(event: dict, kind: str) -> bool:
    return event.get("type") == kind and type(event.get("event_id")) is int


def _job(event: dict) -> str:
    return str(event.get("call_id") or event.get("job_id") or "")
