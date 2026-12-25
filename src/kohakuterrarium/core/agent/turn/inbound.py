"""Session records of what joins an agent's turn.

An input of the user that joins gets one ``user_input_injected`` event.
Messages of other creatures, channel messages, timers and Drive wakes each get
one ``inbound_message`` event with the exact text the model reads and the notice
clients draw, so both a rebuilt conversation and a reloaded chat hold them.
"""

from typing import Any

from kohakuterrarium.core.controller.context import format_events_for_context
from kohakuterrarium.core.conversation.locator import INBOUND_KIND
from kohakuterrarium.core.events import (
    LATER,
    EventType,
    TriggerEvent,
    message_source,
)
from kohakuterrarium.core.incoming.pending import pending_id_of
from kohakuterrarium.core.incoming.startup_output import output_turn
from kohakuterrarium.core.incoming.ways import way_said
from kohakuterrarium.llm.message import content_parts_to_dicts
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

INBOUND_EVENT = "inbound_message"
INPUT_EVENT = "user_input_injected"
# Events that add a message to a turn that is already open.
JOINED_EVENTS = frozenset({INBOUND_EVENT, INPUT_EVENT})
# These have records of their own.
_RECORDED_TYPES = frozenset({EventType.USER_INPUT, EventType.TOOL_COMPLETE})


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
        "from": context.get("source_name")
        or context.get("source")
        or context.get("sender"),
        "source_event_type": context.get("source_event_type"),
        "channel": context.get("channel"),
        "message_id": context.get("message_id") if context.get("channel") else None,
        LATER: context.get(LATER),
    }
    record = {
        key: value if key in ("content", LATER) else str(value)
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


def inbound_row(agent: Any, event: TriggerEvent, content: Any = None) -> dict | None:
    """The log row of ``event`` at the turn it was taken into; ``None`` without text.

    ``content`` is the text the model reads when it is already made.
    """
    if content is None:
        content = format_events_for_context([event])
    if isinstance(content, list):
        content = content_parts_to_dicts(content)
    if not content:
        return None
    turn_index, branch_id, path = output_turn(agent)
    if not turn_index or not branch_id:
        # Like the rest of what happens before the first user message.
        turn_index = branch_id = None
    payload = inbound_payload(event, content)
    if pending_id := pending_id_of(event):
        payload["pending_id"] = pending_id
    return _joined_row(INBOUND_EVENT, payload, turn_index, branch_id, path)


def input_row(agent: Any, event: TriggerEvent, content: Any) -> dict:
    """The log row of an input that joins the turn ``agent`` is in.

    ``user_input`` opens a turn and is kept once per turn and branch, so an
    input that joins one has a type of its own.
    """
    payload = {"content": content}
    if pending_id := pending_id_of(event):
        payload["pending_id"] = pending_id
    if source := message_source(event):
        payload["source"] = source
    if way := way_said(event):
        payload["way"] = way
    return _joined_row(
        INPUT_EVENT,
        payload,
        agent._turn_index,
        agent._branch_id,
        getattr(agent, "_parent_branch_path", None),
    )


def _joined_row(
    kind: str, payload: dict, turn_index: Any, branch_id: Any, path: Any
) -> dict:
    """``payload`` as a complete event of the given turn and branch."""
    row = {**payload, "type": kind, "parent_branch_path": [list(p) for p in path or ()]}
    if turn_index is not None:
        row["turn_index"] = turn_index
    if branch_id is not None:
        row["branch_id"] = branch_id
    return row


async def record_joined(agent: Any, rows: list[dict]) -> bool:
    """Append what one intake brought to the agent's log, with nothing in between.

    The model reads it as one message, and a rebuilt conversation joins the
    rows that are neighbours. Returns whether the log holds them now.
    """
    store = getattr(agent, "session_store", None)
    if store is None or not rows:
        return False
    try:
        await store.run(store.append_events, agent.config.name, rows, commit=False)
        return True
    except Exception as exc:
        logger.warning(
            "Messages that joined a turn were not recorded",
            kinds=[row["type"] for row in rows],
            error=str(exc),
            exc_info=True,
        )
        return False
