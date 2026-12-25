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


def keep_answer(agent: Any, line: str, result: Any, tell: bool = False) -> str:
    """Record what ``line``, as it was typed, was answered; the id of the answer.

    With ``tell`` all who watch the creature get it too. Empty when there is nothing to
    record: for a ``result`` that says nothing or does not stand in the conversation.
    """
    data = result.data if isinstance(result.data, dict) else None
    if not result.consumed:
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
    kind = COMMAND_ERROR if result.error else COMMAND_RESULT
    if (output := getattr(agent, "_session_output", None)) is not None:
        output.record_answer(kind, row)
    router = getattr(agent, "output_router", None)
    if tell and router is not None:
        # Whole under a name of its own: a detail may begin like the label of an activity.
        told = {**row, "answer": row["detail"], "logged": True}
        router.notify_activity(kind.partition(":")[2], row["detail"], metadata=told)
    return answer_id


def told_by_events(result: Any) -> bool:
    """Whether who watches the creature reads the answer in the events of what it did."""
    data = getattr(result, "data", None)
    return isinstance(data, dict) and bool(data.get("told"))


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
    "told_by_events",
]
