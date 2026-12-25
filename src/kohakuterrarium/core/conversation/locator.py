"""Locate canonical user messages without relying on conversation positions."""

import json
from collections.abc import Mapping
from typing import Any

from kohakuterrarium.core.conversation.slips import LOOSE_KIND
from kohakuterrarium.llm.message import TextPart, normalize_content_parts

# ``metadata["kind"]`` of a message that came from another creature, a channel,
# a timer or a Drive.
INBOUND_KIND = "inbound_message"
# ``metadata["kind"]`` of a message that hands the model the results of its tools.
TOOL_FEEDBACK_KIND = "tool_results"

_NOT_SPOKEN = (None, "workspace_moved", LOOSE_KIND)
_NOT_ANSWERABLE = (*_NOT_SPOKEN, TOOL_FEEDBACK_KIND)


def _user_role_kind(message: object) -> str | None:
    """The kind of a ``role=user`` message, "" without one; None for other roles."""
    if getattr(message, "role", None) != "user":
        return None
    return (getattr(message, "metadata", None) or {}).get("kind") or ""


def is_user_turn_message(message: object) -> bool:
    """Whether a message stands for one the user can see as theirs and edit."""
    return _user_role_kind(message) not in (*_NOT_ANSWERABLE, INBOUND_KIND)


def is_answerable_message(message: object) -> bool:
    """Whether the user or someone else says something to the model here."""
    return _user_role_kind(message) not in _NOT_ANSWERABLE


def is_summary_message(message: object) -> bool:
    """Whether a message is the summary that a compaction left."""
    return is_summary(vars(message))


def is_summary(message: Mapping[str, Any]) -> bool:
    """:func:`is_summary_message` for a message as it is written down."""
    content = message.get("content")
    return bool((message.get("metadata") or {}).get("compact_summary")) or (
        message.get("role") == "assistant"
        and isinstance(content, str)
        and content.startswith("[Previous context summary (compact round ")
    )


def joined_answer(message: object) -> bool:
    """Whether a message came while the model answered and is no part of the answer.

    Someone said it, or a job in the background delivered it.
    """
    delivered = (getattr(message, "metadata", None) or {}).get("delivered") is True
    return (delivered or is_answerable_message(message)) and not opens_reply(message)


def opens_reply(message: object) -> bool:
    """Whether the model began to answer at this message.

    Results of its own tools, and messages that joined while it worked, come in
    the middle of an answer; they carry no turn.
    """
    if _user_role_kind(message) in _NOT_SPOKEN:
        return False
    metadata = message.metadata or {}
    if isinstance(metadata.get("turn_index"), int):
        return True
    return is_answerable_message(message) and metadata.get("origin_known") is not False


def feedback_jobs(messages: list[object]) -> set[str]:
    """The jobs whose results ``messages`` hand to the model."""
    return {
        str(job)
        for message in messages
        if _user_role_kind(message) == TOOL_FEEDBACK_KIND
        for job in message.metadata.get("job_ids") or ()
    }


def results_before(messages: list[object], index: int) -> int:
    """Where the results begin that were handed over right before ``index``."""
    while index and _user_role_kind(messages[index - 1]) == TOOL_FEEDBACK_KIND:
        index -= 1
    return index


def turn_opening_index(messages: list[object], turn_index: int) -> int:
    """Index of the message that opened ``turn_index``, or -1 when none is known.

    Without turn labels it is the last message the user began a turn with.
    """
    for index, message in enumerate(messages):
        if (
            is_answerable_message(message)
            and (message.metadata or {}).get("turn_index") == turn_index
        ):
            return index
    return next(
        (
            index
            for index in range(len(messages) - 1, -1, -1)
            if is_user_turn_message(messages[index]) and opens_reply(messages[index])
        ),
        -1,
    )


def place_in_turn(messages: list[object], index: int) -> tuple[int | None, int]:
    """The turn ``index`` lies in and how many of its messages come before.

    Outside every turn the count begins after the system prompt.
    """
    for message in reversed(messages[: index + 1]):
        turn = (getattr(message, "metadata", None) or {}).get("turn_index")
        if is_answerable_message(message) and isinstance(turn, int) and turn > 0:
            return turn, index - turn_opening_index(messages, turn)
    return None, sum(
        getattr(message, "role", None) != "system" for message in messages[:index]
    )


def _content_signature(content: object) -> tuple[str, str]:
    """Return a stable text/attachment signature for persisted message content."""
    normalized = normalize_content_parts(content)  # type: ignore[arg-type]
    if isinstance(normalized, str):
        return normalized, "[]"
    if not isinstance(normalized, list):
        return "", "[]"

    text = "\n\n".join(part.text for part in normalized if isinstance(part, TextPart))
    attachments = [
        part.to_dict() for part in normalized if not isinstance(part, TextPart)
    ]
    return text, json.dumps(
        attachments,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def user_message_indices_for_turn(
    messages: list[object],
    turn_index: int,
) -> list[int]:
    """Return user-message indices carrying the requested persisted turn."""
    indices: list[int] = []
    for idx, msg in enumerate(messages):
        metadata = getattr(msg, "metadata", None)
        if (
            is_user_turn_message(msg)
            and isinstance(metadata, dict)
            and metadata.get("turn_index") == turn_index
        ):
            indices.append(idx)
    return indices


def user_message_indices_for_content(
    messages: list[object],
    content: object,
) -> list[int]:
    """Return user-message indices whose normalized content matches exactly."""
    signature = _content_signature(content)
    return [
        idx
        for idx, msg in enumerate(messages)
        if is_user_turn_message(msg)
        and _content_signature(getattr(msg, "content", None)) == signature
    ]
