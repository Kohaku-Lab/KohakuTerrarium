"""What a model reads of the calls it made, and what plugins learn of them.

The same for a creature and for its sub-agents, from the ``Ending`` of each call.
"""

from collections.abc import Callable, Iterable, Mapping
from typing import Any

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.locator import TOOL_FEEDBACK_KIND
from kohakuterrarium.core.jobs.ending import Ending
from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.llm.message import ContentPart, Message, TextPart
from kohakuterrarium.modules.plugin.calls import CallEnd

# One piece of feedback: words, or words with pictures.
Piece = str | list[ContentPart]


def put_results(
    conversation: Conversation,
    endings: Iterable[Ending],
    call_ids: Mapping[str, str],
    *,
    native: bool,
    name_of: Callable[[str], str] | None = None,
) -> list[Message]:
    """Put the ends of calls into the conversation, and return the messages.

    A text format has one message for all of them. The metadata of a message names its
    jobs. ``name_of`` gives the function that was called for a job.
    """
    endings = list(endings)
    if native:
        return [
            conversation.append(
                "tool",
                ending.told(),
                tool_call_id=call_ids.get(ending.job_id, ending.job_id),
                name=(name_of or _name_in)(ending.job_id),
                metadata={"job_id": ending.job_id, "tool_result_phase": "final"},
            )
            for ending in endings
        ]
    if not endings:
        return []
    feedback = {
        "origin_known": False,
        "kind": TOOL_FEEDBACK_KIND,
        "job_ids": [ending.job_id for ending in endings],
        "tool_result_phase": "final",
    }
    told = joined(ending.block() for ending in endings)
    return [conversation.append("user", told, metadata=feedback)]


def _name_in(job_id: str) -> str:
    return make_job_label(job_id)[0]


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


__all__ = ["Piece", "call_end", "joined", "put_results"]
