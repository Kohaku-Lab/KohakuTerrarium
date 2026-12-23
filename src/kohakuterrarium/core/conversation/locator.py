"""Locate canonical user messages without relying on conversation positions."""

import json

from kohakuterrarium.core.conversation.slips import LOOSE_KIND
from kohakuterrarium.llm.message import TextPart, normalize_content_parts

# ``metadata["kind"]`` of a message that came from another creature, a channel,
# a timer or a Drive.
INBOUND_KIND = "inbound_message"


_NOT_ANSWERABLE = (None, "workspace_moved", LOOSE_KIND)


def _user_role_kind(message: object) -> str | None:
    """The kind of a ``role=user`` message, "" without one; None for other roles."""
    if getattr(message, "role", None) != "user":
        return None
    return (getattr(message, "metadata", None) or {}).get("kind") or ""


def is_user_turn_message(message: object) -> bool:
    """Whether a message stands for one the user can see as theirs and edit."""
    return _user_role_kind(message) not in (*_NOT_ANSWERABLE, INBOUND_KIND)


def is_answerable_message(message: object) -> bool:
    """Whether a reply can be generated again from this message."""
    return _user_role_kind(message) not in _NOT_ANSWERABLE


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
            and metadata.get("kind") != "tool_results"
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
