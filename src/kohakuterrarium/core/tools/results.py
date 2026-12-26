"""What a model reads of the calls it made, and what plugins learn of them.

The same for a creature and for its sub-agents, from the ``Ending`` of each call.
"""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.core.conversation.locator import TOOL_FEEDBACK_KIND
from kohakuterrarium.core.jobs.ending import Ending
from kohakuterrarium.core.loop.calls import ModelCall
from kohakuterrarium.llm.message import (
    ContentPart,
    Message,
    TextPart,
    create_message,
    normalize_content_parts,
)
from kohakuterrarium.modules.plugin.calls import CallEnd

# One piece of feedback: words, or words with pictures.
Piece = str | list[ContentPart]


def result_messages(calls: Iterable[ModelCall]) -> list[Message]:
    """The messages by which the model reads how ``calls`` have ended.

    A call that its service has a name for gets an answer of its own, those written in
    the text have one message together. The metadata of a message names its jobs.
    """
    calls = list(calls)
    messages = [result_message(call) for call in calls if call.call_id]
    in_text = [call for call in calls if not call.call_id]
    if in_text:
        metadata = {
            "origin_known": False,
            "kind": TOOL_FEEDBACK_KIND,
            "job_ids": [call.job_id for call in in_text],
            "tool_result_phase": "final",
        }
        told = joined(call.ending.block() for call in in_text)
        messages.append(_message("user", told, metadata=metadata))
    return messages


def result_message(call: ModelCall) -> Message:
    """The answer to a call that has ended, by the name its service has for it."""
    metadata = {"job_id": call.job_id, "tool_result_phase": "final"}
    return _answer(call, call.ending.told(), metadata)


def running_message(call: ModelCall) -> Message:
    """The answer to a call that goes on in the background."""
    phase = "final" if call.was_moved else "pending"
    metadata = {"job_id": call.job_id, "tool_result_phase": phase}
    return _answer(call, call.word, metadata)


def _answer(call: ModelCall, content: Piece, metadata: dict[str, Any]) -> Message:
    return _message(
        "tool",
        content,
        tool_call_id=call.call_id,
        name=call.name,
        metadata=metadata,
    )


def _message(role: str, content: Piece, **fields: Any) -> Message:
    return create_message(role, normalize_content_parts(content), **fields)


def joined(pieces: Iterable[Piece]) -> Piece:
    """``pieces`` with an empty line between them; words alone stay a string."""
    parts: list[ContentPart] = []
    for piece in filter(None, pieces):
        added = [TextPart(text=piece)] if isinstance(piece, str) else list(piece)
        if parts:
            parts.append(TextPart(text="\n\n"))
        parts.extend(added)
    if all(isinstance(part, TextPart) for part in parts):
        return "".join(part.text for part in parts)
    return parts


def call_end(
    kind: str, name: str, args: dict[str, Any], ending: Ending
) -> CallEnd | None:
    """What plugins learn of a call; None when it was stopped, which says nothing of it."""
    if ending.stopped:
        return None
    given = {key: value for key, value in args.items() if not key.startswith("_")}
    return CallEnd(kind, name, given, not ending.refused, ending.ok, ending.error)


__all__ = [
    "Piece",
    "call_end",
    "joined",
    "result_message",
    "result_messages",
    "running_message",
]
