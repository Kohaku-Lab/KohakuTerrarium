"""Multimodal conversation history, retention, and serialization."""

import json
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import datetime
from itertools import groupby
from typing import Any

from kohakuterrarium.errors import ConversationSealedError
from kohakuterrarium.llm.message import (
    ADDED_TOOLS_KEY,
    ContentPart,
    FilePart,
    ImagePart,
    Message,
    MessageContent,
    MessageList,
    Role,
    TextPart,
    content_part_from_dict,
    coalesce_user_contents,
    create_message,
    messages_to_dicts,
    normalize_content_parts,
    says_nothing,
)
from kohakuterrarium.core.conversation.calls import sendable_calls
from kohakuterrarium.core.conversation.locator import opens_reply
from kohakuterrarium.core.conversation.old_pictures import without_old_pictures
from kohakuterrarium.core.conversation.slips import (
    SLIPS_KEY,
    loaded_metadata,
    render_slips,
    slips_after_drop,
    slips_message,
)
from kohakuterrarium.core.conversation.sent_prompt import (
    added_tools,
    forget_sent_prompt,
)
from kohakuterrarium.core.conversation.sanitize import (  # noqa: F401
    _is_empty_content,
)
from kohakuterrarium.core.conversation.sanitize import (
    normalize_tool_names,
    prune_orphan_tool_pairs as _prune_orphan_tool_pairs,
)
from kohakuterrarium.core.conversation.sanitize import (
    sanitize_orphan_tool_pairs as _sanitize_orphan_tool_pairs,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _coalesce_notices(messages: list[dict], notices: set[int]) -> list[dict]:
    """Keep a notice in order within the user input beside it."""
    result = []
    for user, group in groupby(
        enumerate(messages), lambda row: row[1]["role"] == "user"
    ):
        rows = list(group)
        if user and len(rows) > 1 and any(i in notices for i, _ in rows):
            tools = [tool for _, m in rows for tool in m.get(ADDED_TOOLS_KEY) or ()]
            result.append(
                {
                    "role": "user",
                    "content": coalesce_user_contents([m["content"] for _, m in rows]),
                    **({ADDED_TOOLS_KEY: tools} if tools else {}),
                }
            )
        else:
            result.extend(m for _, m in rows)
    return result


def _get_content_text_length(content: MessageContent) -> int:
    """Get text length of message content (text, multimodal, or None)."""
    if content is None:
        return 0
    if isinstance(content, str):
        return len(content)
    return sum(len(part.text) for part in content if isinstance(part, TextPart))


def _round_start(messages: MessageList) -> int:
    """Where the calls stand whose results come in now; the end without any."""
    at = len(messages)
    while at and messages[at - 1].role == "tool":
        at -= 1
    if at and messages[at - 1].role == "assistant" and messages[at - 1].tool_calls:
        return at - 1
    return len(messages)


@dataclass
class ConversationConfig:
    """Configure retention and provider-safe tool-pair sanitization."""

    max_messages: int = 0
    keep_system: bool = True
    sanitize_orphan_tool_calls: bool = True


@dataclass
class ConversationMetadata:
    """Metadata about a conversation."""

    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    message_count: int = 0
    total_chars: int = 0


class Conversation:
    """Maintain message history, context metadata, and JSON persistence."""

    def __init__(self, config: ConversationConfig | None = None):
        """Initialize an empty conversation with optional retention settings."""
        self.config = config or ConversationConfig()
        self._messages: MessageList = []
        self._metadata = ConversationMetadata()
        self._sealed = False
        self._history_token = object()

    @property
    def history_token(self) -> object:
        """Opaque runtime identity for history-derived caches, stable across appends and compaction."""
        return self._history_token

    @property
    def sealed(self) -> bool:
        """Whether writes are rejected after an incomplete agent shutdown."""
        return getattr(self, "_sealed", False)

    def seal(self) -> None:
        """Reject every later mutation until :meth:`unseal`."""
        self._sealed = True

    def unseal(self) -> None:
        """Accept mutations again once no abandoned writer is alive."""
        self._sealed = False

    def check_writable(self) -> None:
        """Raise ``ConversationSealedError`` when the conversation is sealed."""
        if getattr(self, "_sealed", False):
            raise ConversationSealedError(
                "Conversation is sealed after an incomplete agent shutdown"
            )

    def append(
        self,
        role: Role | str,
        content: MessageContent,
        **kwargs: Any,
    ) -> Message:
        """
        Append a message to the conversation.

        Args:
            role: Message role (system, user, assistant, tool)
            content: Message content (str or list[ContentPart] for multimodal)
            **kwargs: Additional message parameters (name, tool_call_id, etc.)

        Returns:
            The created Message object
        """
        self.check_writable()
        content = normalize_content_parts(content)
        msg = create_message(role, content, **kwargs)  # type: ignore
        self._messages.append(msg)

        content_length = _get_content_text_length(content)
        self._metadata.message_count += 1
        self._metadata.total_chars += content_length
        self._metadata.updated_at = datetime.now()

        is_multimodal = isinstance(content, list)
        image_count = 0
        if is_multimodal:
            image_count = sum(1 for p in content if isinstance(p, ImagePart))

        logger.debug(
            "Message appended",
            role=role,
            content_length=content_length,
            total_messages=len(self._messages),
            multimodal=is_multimodal,
            images=image_count if image_count else None,
        )

        self._maybe_truncate()

        return msg

    def append_message(self, message: Message) -> None:
        """Append an existing Message object."""
        self.check_writable()
        self._messages.append(message)
        self._metadata.message_count += 1
        self._metadata.total_chars += _get_content_text_length(message.content)
        self._metadata.updated_at = datetime.now()
        self._maybe_truncate()

    def _maybe_truncate(self) -> None:
        """Truncate messages if message count limit exceeded."""
        if self.config.max_messages <= 0:
            return

        # System prompts remain at the front even when recent history is trimmed.
        system_messages: list[Message] = []
        other_messages: list[Message] = []

        if self.config.keep_system:
            for msg in self._messages:
                if msg.role == "system":
                    system_messages.append(msg)
                else:
                    other_messages.append(msg)
        else:
            other_messages = list(self._messages)

        max_other = max(1, self.config.max_messages - len(system_messages))
        if len(other_messages) > max_other:
            start = len(other_messages) - max_other
            other_messages = other_messages[min(start, _round_start(other_messages)) :]
            logger.debug("Truncated by message count", kept=len(other_messages))

        self._messages = system_messages + other_messages
        self._metadata.total_chars = sum(
            _get_content_text_length(m.content) for m in self._messages
        )

    def unanswered_tool_call(self, tool_call_id: str) -> Message | None:
        """Return the current assistant announcement if this response slot is open."""
        for msg in reversed(self._messages):
            if msg.role == "tool" and msg.tool_call_id == tool_call_id:
                break
            if msg.role == "user":
                break
            if msg.role == "assistant":
                if any(call.get("id") == tool_call_id for call in msg.tool_calls or ()):
                    return msg
                break
        return None

    def owes_tool_response(
        self, tool_call_id: str, announcement: Message | None
    ) -> bool:
        """Whether this particular announcement still owns an open response slot."""
        return (
            announcement is not None
            and self.unanswered_tool_call(tool_call_id) is announcement
        )

    def to_messages(
        self,
        *,
        preserve_pending_tail: bool = False,
        include_metadata: bool = False,
        slips: bool = False,
        known_names: Collection[str] = (),
    ) -> list[dict[str, Any]]:
        """Return provider message dictionaries with valid native tool pairs.

        ``preserve_pending_tail`` retains an in-flight tool announcement only for
        persistence; provider generation rejects unanswered trailing calls.
        ``include_metadata`` is for session snapshots only; provider calls leave
        it disabled so internal message identity never reaches the wire.
        ``slips`` is for provider calls only; it puts the slips a message
        carries into its text, cuts texts there is no room for, leaves out
        answers that say nothing and old pictures of a screen, and makes calls
        saved with a fault sound; ``known_names`` of tools stay as they are.
        """
        given = [m.as_sent() for m in self._messages] if slips else self._messages
        messages = normalize_tool_names(messages_to_dicts(given))
        if include_metadata:
            for msg, serialized in zip(self._messages, messages):
                if msg.metadata:
                    serialized["metadata"] = dict(msg.metadata)
        else:
            messages, notices = self._with_notices(messages, slips)
            if notices:
                messages = _coalesce_notices(messages, notices)
        if slips:
            messages = sendable_calls(messages, known_names)
        if self.config.sanitize_orphan_tool_calls:
            messages = self.sanitize_orphan_tool_pairs(
                messages, preserve_pending_tail=preserve_pending_tail
            )
        if slips:
            messages = [m for m in messages if not says_nothing(m)]
            messages = without_old_pictures(messages)
        return messages

    def _with_notices(
        self, messages: list[dict[str, Any]], slips: bool
    ) -> tuple[list[dict[str, Any]], set[int]]:
        """Put slips into ``messages``; name the rows that join a user message beside."""
        rows: list[dict[str, Any]] = []
        notices: set[int] = set()
        for msg, serialized in zip(self._messages, messages):
            if msg.metadata.get("kind") == "workspace_moved":
                notices.add(len(rows))
            rows.append(serialized)
            own = msg.metadata.get(SLIPS_KEY) if slips else None
            if own and msg.role == "user":
                serialized["content"] = render_slips(serialized["content"], own)
            elif own:
                notices.add(len(rows))
                rows.append(slips_message(own))
            if own and (tools := added_tools(own)):
                rows[-1][ADDED_TOOLS_KEY] = tools
        return rows, notices

    def snapshot_messages(
        self,
        *,
        preserve_pending_tail: bool = False,
    ) -> list[dict[str, Any]]:
        """Serialize this conversation for a persisted snapshot.

        Snapshots are the one place message identity metadata is allowed
        (see :meth:`to_messages`); every snapshot writer must include it,
        otherwise resume treats the snapshot as legacy and backfills. Use
        this helper instead of calling ``to_messages`` directly.
        """
        return self.to_messages(
            preserve_pending_tail=preserve_pending_tail,
            include_metadata=True,
        )

    @staticmethod
    def sanitize_orphan_tool_pairs(
        messages: list[dict[str, Any]],
        *,
        preserve_pending_tail: bool = False,
    ) -> list[dict[str, Any]]:
        """Return messages with unmatched native tool calls and results removed."""
        return _sanitize_orphan_tool_pairs(
            messages, preserve_pending_tail=preserve_pending_tail
        )

    def prune_orphan_tool_pairs(self, *, preserve_pending_tail: bool = False) -> int:
        """Prune in-memory orphan tool pairs and return the removal count.

        This prevents repeated warnings from copy-only wire sanitization; persisted
        session data remains untouched.
        """
        return _prune_orphan_tool_pairs(
            self, preserve_pending_tail=preserve_pending_tail
        )

    def get_messages(self) -> MessageList:
        """Get the raw Message objects."""
        return list(self._messages)

    def get_context_length(self) -> int:
        """
        Get current context length in characters.

        Note: This is text characters only (excludes image data).
        For token estimation, divide by ~4 for English text.
        Images consume additional tokens (~85 for low detail, ~765+ for high).
        """
        return sum(_get_content_text_length(msg.content) for msg in self._messages)

    def get_image_count(self) -> int:
        """Get total number of images in conversation."""
        count = 0
        for msg in self._messages:
            if isinstance(msg.content, list):
                count += sum(1 for p in msg.content if isinstance(p, ImagePart))
        return count

    def get_system_message(self) -> Message | None:
        """Get the first system message in the conversation, if any."""
        for msg in self._messages:
            if msg.role == "system":
                return msg
        return None

    def get_last_message(self) -> Message | None:
        """Get the last message in the conversation."""
        return self._messages[-1] if self._messages else None

    def get_last_assistant_message(self) -> Message | None:
        """Get the last assistant message."""
        for msg in reversed(self._messages):
            if msg.role == "assistant":
                return msg
        return None

    def truncate_from(self, index: int) -> list[Message]:
        """Remove messages from ``index`` onward.

        Leading system message(s) are never removed: an ``index`` that
        would cut into them is clamped up to just past them, so
        ``truncate_from(0)`` rewinds to a fresh conversation that still
        carries the system prompt. Returns the removed messages.
        Used by edit/regenerate/rewind features.
        """
        self.check_writable()
        if index < 0 or index >= len(self._messages):
            return []
        leading_system = 0
        for msg in self._messages:
            if msg.role == "system":
                leading_system += 1
            else:
                break
        index = max(index, leading_system)
        if index >= len(self._messages):
            return []
        self._history_token = object()
        removed = self._messages[index:]
        self._messages = self._messages[:index]
        self._metadata.message_count = len(self._messages)
        self._metadata.total_chars = sum(
            _get_content_text_length(m.content) for m in self._messages
        )
        return removed

    def find_last_user_index(self) -> int:
        """Return the index of the last message a reply began at, or -1 if none.

        A message filed under no turn, such as the startup prompt, counts only
        when there is no other.
        """
        outside_turns = -1
        for i in range(len(self._messages) - 1, -1, -1):
            message = self._messages[i]
            if not opens_reply(message):
                continue
            if message.metadata.get("turn_index") != 0:
                return i
            outside_turns = max(outside_turns, i)
        return outside_turns

    def clear(self, keep_system: bool = True) -> None:
        """
        Clear the conversation history.

        Args:
            keep_system: If True, keep system messages
        """
        self.check_writable()
        self._history_token = object()
        if keep_system:
            self._messages = [m for m in self._messages if m.role == "system"]
            forget_sent_prompt(self._messages)
        else:
            self._messages = []

        self._metadata.message_count = len(self._messages)
        self._metadata.total_chars = sum(
            _get_content_text_length(m.content) for m in self._messages
        )
        logger.debug("Conversation cleared", kept_messages=len(self._messages))

    def adopt_contents(self, other: "Conversation") -> None:
        """Replace this conversation's messages and metadata with ``other``'s.

        Identity and retention config stay, so holders of this object keep a
        live conversation.
        """
        self.check_writable()
        self._history_token = object()
        self._messages = other._messages
        self._metadata = other._metadata

    def __len__(self) -> int:
        """Return number of messages."""
        return len(self._messages)

    def __bool__(self) -> bool:
        """Return True if conversation has messages."""
        return len(self._messages) > 0

    def _serialize_content(self, content: MessageContent) -> Any:
        """Serialize message content to JSON-compatible format.

        Emits the **nested** OpenAI-style ``image_url`` shape to match
        ``ImagePart.to_dict()`` and the Chat Completions wire format:

        ``{"type":"image_url","image_url":{"url":..,"detail":..},"meta":{..}}``

        The legacy flat shape (``{url, detail, source_type, source_name}``
        at the top level) remains readable via ``_deserialize_content``.
        """
        if isinstance(content, str):
            return content

        parts = []
        for part in content:
            if isinstance(part, TextPart):
                parts.append({"type": "text", "text": part.text})
            elif isinstance(part, (ImagePart, FilePart)):
                parts.append(part.to_dict())
        return parts

    def _serialize_metadata(self, msg: Message) -> dict[str, Any]:
        """Message metadata that fits the parts ``_serialize_content`` keeps."""
        slips = msg.metadata.get(SLIPS_KEY)
        if not slips or not isinstance(msg.content, list):
            return msg.metadata
        kept = [
            isinstance(part, (TextPart, ImagePart, FilePart)) for part in msg.content
        ]
        return {**msg.metadata, SLIPS_KEY: slips_after_drop(slips, kept)}

    def _deserialize_content(self, content: Any) -> MessageContent:
        """Deserialize message content from JSON.

        Accepts both the current nested shape and the legacy flat shape
        so sessions written before the normalization continue to load.
        """
        if isinstance(content, str):
            return content

        parts: list[ContentPart] = []
        for item in content:
            kind = item.get("type")
            if kind == "text":
                parts.append(TextPart(text=item.get("text", "")))
            elif kind == "file":
                parts.append(content_part_from_dict(item))
            elif kind == "image_url":
                # Accept the legacy flat shape so older sessions remain readable.
                place = (item.get("meta") or {}).get("place")
                if "image_url" in item and isinstance(item["image_url"], dict):
                    img = item["image_url"]
                    url = img.get("url", "")
                    detail = img.get("detail", "low")
                    meta = item.get("meta") or {}
                    source_type = meta.get("source_type")
                    source_name = meta.get("source_name")
                else:
                    url = item.get("url", "")
                    detail = item.get("detail", "low")
                    source_type = item.get("source_type")
                    source_name = item.get("source_name")
                parts.append(
                    ImagePart(
                        url=url,
                        detail=detail,
                        source_type=source_type,
                        source_name=source_name,
                        place=place,
                    )
                )
        return parts

    def to_json(self) -> str:
        """Serialize conversation to JSON string.

        ``tool_calls`` and ``extra_fields`` (the pocket that holds
        reasoning_content / reasoning_details / other provider-specific
        assistant fields) are persisted so resumed sessions preserve
        whatever stateful-chain data the provider expects back.
        """
        data = {
            "messages": [
                {
                    "role": msg.role,
                    "content": self._serialize_content(msg.content),
                    "name": msg.name,
                    "tool_call_id": msg.tool_call_id,
                    "tool_calls": msg.tool_calls,
                    "extra_fields": msg.extra_fields or None,
                    "metadata": self._serialize_metadata(msg),
                }
                for msg in self._messages
            ],
            "metadata": {
                "created_at": self._metadata.created_at.isoformat(),
                "updated_at": self._metadata.updated_at.isoformat(),
                "message_count": self._metadata.message_count,
                "total_chars": self._metadata.total_chars,
            },
        }
        return json.dumps(data, ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, json_str: str) -> "Conversation":
        """Deserialize conversation from JSON string."""
        data = json.loads(json_str)
        conv = cls()

        for msg_data in data.get("messages", []):
            content = conv._deserialize_content(msg_data["content"])
            extras = msg_data.get("extra_fields") or {}
            msg = create_message(
                role=msg_data["role"],
                content=content,
                name=msg_data.get("name"),
                tool_call_id=msg_data.get("tool_call_id"),
                tool_calls=msg_data.get("tool_calls"),
                extra_fields=extras,
            )
            msg.metadata = loaded_metadata(msg_data.get("metadata"))
            conv._messages.append(msg)

        if "metadata" in data:
            meta = data["metadata"]
            conv._metadata = ConversationMetadata(
                created_at=datetime.fromisoformat(meta["created_at"]),
                updated_at=datetime.fromisoformat(meta["updated_at"]),
                message_count=meta["message_count"],
                total_chars=meta["total_chars"],
            )

        return conv

    def __repr__(self) -> str:
        return (
            f"Conversation(messages={len(self._messages)}, "
            f"context_chars={self.get_context_length()})"
        )
