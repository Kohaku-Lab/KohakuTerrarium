"""Session records of what reaches an agent from someone other than its user.

Messages of other creatures, channel messages, timers and Drive wakes each get
one ``inbound_message`` event with the exact text the model reads and the notice
clients draw, so both a rebuilt conversation and a reloaded chat hold them.
"""

from collections.abc import Collection
from typing import Any

from kohakuterrarium.core.agent.turn.startup_output import output_turn
from kohakuterrarium.core.controller.context import format_events_for_context
from kohakuterrarium.core.conversation.locator import INBOUND_KIND
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.slips.model import SLIP_EVENT
from kohakuterrarium.llm.message import content_parts_to_dicts
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

INBOUND_EVENT = "inbound_message"
# Events that add a message to a turn that is already open.
JOINED_EVENTS = frozenset({INBOUND_EVENT, "user_input_injected"})
_SLIP_FIELDS = ("slip_id", "slip_text", "key", "in_summary", "meta", "back")
_JOINED_FIELDS = (
    "content",
    "source",
    "event_type",
    "from",
    "source_event_type",
    "channel",
    "notice",
    *_SLIP_FIELDS,
)
_JOB_EVENTS = frozenset(
    {"tool_call", "tool_result", "subagent_call", "subagent_result"}
)
# The place of an event in the log, and the tokens its job used once.
_OWN_FIELDS = frozenset(
    {
        "type",
        "event_id",
        "ts",
        "turn_index",
        "branch_id",
        "parent_branch_path",
        "total_tokens",
        "prompt_tokens",
        "completion_tokens",
        "cached_tokens",
    }
)
# These have records of their own.
_RECORDED_TYPES = frozenset(
    {EventType.USER_INPUT, EventType.TOOL_COMPLETE, EventType.SUBAGENT_OUTPUT}
)


def is_inbound(event: TriggerEvent) -> bool:
    """Whether ``event`` brings text that neither the user nor a job wrote."""
    return event.type not in _RECORDED_TYPES


def inbound_metadata(events: list[TriggerEvent]) -> dict[str, Any]:
    """Message metadata for ``events`` folded into one; empty when the user wrote in it."""
    if any(event.type == EventType.USER_INPUT for event in events):
        return {}
    if not any(is_inbound(event) for event in events):
        return {}
    return {"kind": INBOUND_KIND}


def inbound_payload(event: TriggerEvent, content: Any) -> dict[str, Any]:
    """The record of ``event``: what the model reads, and where it came from."""
    context = event.context or {}
    payload = {
        "content": content,
        "event_type": event.type,
        "from": context.get("source") or context.get("sender"),
        "source_event_type": context.get("source_event_type"),
        "channel": context.get("channel"),
    }
    record = {
        key: value if key == "content" else str(value)
        for key, value in payload.items()
        if value
    }
    if event.notice is not None:
        record["notice"] = {
            "activity": event.notice.activity,
            "detail": event.notice.detail,
            **event.notice.metadata,
        }
        if record["notice"].get("content") == content:
            del record["notice"]["content"]
    return record


async def record_inbound(agent: Any, event: TriggerEvent, content: Any = None) -> bool:
    """Append ``event`` to the agent's log at the turn it was taken into.

    ``content`` is the text the model reads when it is already made. Returns
    whether the log holds the event now.
    """
    store = getattr(agent, "session_store", None)
    if store is None:
        return False
    try:
        if content is None:
            content = format_events_for_context([event])
        if isinstance(content, list):
            content = content_parts_to_dicts(content)
        if not content:
            return False
        turn_index, branch_id, path = output_turn(agent)
        if not turn_index or not branch_id:
            # Like the rest of what happens before the first user message.
            turn_index = branch_id = None
        await store.run(
            store.append_event,
            agent.config.name,
            INBOUND_EVENT,
            inbound_payload(event, content),
            turn_index=turn_index,
            branch_id=branch_id,
            parent_branch_path=[tuple(pair) for pair in path or ()],
        )
        return True
    except Exception as exc:
        logger.warning(
            "Inbound message was not recorded",
            event_type=event.type,
            error=str(exc),
            exc_info=True,
        )
        return False


def _carried(event: dict[str, Any], jobs: Collection[str]) -> dict[str, Any] | None:
    """What a new branch repeats of ``event``; None when it does not keep it."""
    kind = event["type"]
    if kind in _JOB_EVENTS:
        if (event.get("call_id") or event.get("job_id")) not in jobs:
            return None
        return {k: v for k, v in event.items() if k not in _OWN_FIELDS}
    if kind in JOINED_EVENTS or kind == SLIP_EVENT and event.get("back") is not None:
        return {key: event[key] for key in _JOINED_FIELDS if key in event}
    return None


def carry_joined_messages(
    store: Any,
    agent_name: str,
    turn_index: int,
    branches: tuple[int, int],
    parent_branch_path: list[tuple[int, int]],
    jobs: Collection[str] = (),
) -> None:
    """Repeat what joined a turn on the branch that keeps it.

    These are the calls and results of ``jobs``, then the messages of others and
    of the user, each with its slips.

    ``branches`` are the branch that holds them and the new one.
    """
    source, target = branches
    kept = [
        (event["type"], payload)
        for event in store.get_events(agent_name)
        if (event.get("turn_index"), event.get("branch_id")) == (turn_index, source)
        and (payload := _carried(event, jobs)) is not None
    ]
    for kind, payload in sorted(kept, key=lambda item: item[0] not in _JOB_EVENTS):
        store.append_event(
            agent_name,
            kind,
            payload,
            turn_index=turn_index,
            branch_id=target,
            parent_branch_path=parent_branch_path,
        )
