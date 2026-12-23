"""The conversation as it was before the last answer, once a summary tells of it."""

from collections.abc import Sequence
from typing import Any

from kohakuterrarium.core.agent.history.message_history import replay_with_settled_tools
from kohakuterrarium.core.agent.history.raw_history import (
    UserMessageSelector,
    prepare_raw_prefix_for_target,
)
from kohakuterrarium.core.agent.turn.inbound import JOINED_EVENTS
from kohakuterrarium.core.compact.branch import (
    compact_source_path_from_event,
    is_summary_message,
)
from kohakuterrarium.core.compact.splice import REATTACHED
from kohakuterrarium.core.conversation.branch import build_branch_conversation
from kohakuterrarium.core.conversation.snapshot import (
    replay_context,
    replayed_compact_state,
)
from kohakuterrarium.core.conversation.source import PreparedHistorySource
from kohakuterrarium.errors import ConflictError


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
    # An answer begins with the run it was given in, or behind the question.
    begins = [e["event_id"] for e in turn if e.get("type") == "processing_start"]
    begins = begins or [event["event_id"] + 1 for event in questions]
    if not begins:
        raise ConflictError("Cannot find the answer to generate again in the session")
    start = begins[-1]
    joined = {e["event_id"] for e in turn if e.get("type") in JOINED_EVENTS}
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
        before, view, source.cutoff, None, replay_with_settled_tools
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
