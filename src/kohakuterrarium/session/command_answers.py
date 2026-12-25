"""What a command answered a person, as a row in the log of the creature.

Every view of the conversation shows it where it was given; the model never reads it.
"""

from collections.abc import Iterable
from typing import Any
from uuid import uuid4

COMMAND_RESULT = "activity:command_result"
COMMAND_ERROR = "activity:command_error"
COMMAND_ANSWERS = frozenset({COMMAND_RESULT, COMMAND_ERROR})

# Answers that ask something back, or open a conversation of their own.
_NOT_SHOWN = frozenset({"confirm", "select", "side_conversation"})


def keep_answer(agent: Any, line: str, result: Any) -> str:
    """Record what ``line``, as it was typed, was answered; the id of the answer.

    Empty when nothing is recorded: without a session, and for a ``result`` that says
    nothing or does not stand in the conversation.
    """
    output = getattr(agent, "_session_output", None)
    data = result.data if isinstance(result.data, dict) else None
    if output is None or not result.consumed:
        return ""
    if not (result.error or result.output or data):
        return ""
    if not result.error and data and data.get("type") in _NOT_SHOWN:
        return ""
    answer_id = uuid4().hex
    row = {
        "command": line.strip(),
        "detail": result.error or result.output,
        "answer_id": answer_id,
        **({"shown": data} if data and not result.error else {}),
        **({"given_at": result.given_at} if result.given_at else {}),
    }
    output.record_answer(COMMAND_ERROR if result.error else COMMAND_RESULT, row)
    return answer_id


def in_order_given(events: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """``events`` with every answer before what its command did, as a view shows them."""
    shown: list[dict[str, Any]] = []
    for event in events:
        at = len(shown)
        given_at = event.get("given_at")
        if given_at and event.get("type") in COMMAND_ANSWERS:
            while at and shown[at - 1].get("ts", 0) >= given_at:
                at -= 1
        shown.insert(at, event)
    return shown


__all__ = [
    "COMMAND_ANSWERS",
    "COMMAND_ERROR",
    "COMMAND_RESULT",
    "in_order_given",
    "keep_answer",
]
