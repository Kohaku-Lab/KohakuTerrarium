"""Multimodal conversation history, retention, and serialization."""

import json
from collections.abc import (
    Callable,
    Collection,
    Iterable,
    Iterator,
    Mapping,
    Sequence,
)
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from itertools import groupby
from typing import TYPE_CHECKING, Any

from karyo.creature import Line, ToolCall
from karyo.creature import Message as LineMessage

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
    changed,
    content_part_from_dict,
    coalesce_user_contents,
    create_message,
    messages_to_dicts,
    normalize_content_parts,
    says_nothing,
)
from kohakuterrarium.core.conversation.calls import SoundCalls, sendable_calls
from kohakuterrarium.core.conversation.locator import opens_reply
from kohakuterrarium.core.conversation.mend import (
    answered_name,
    call_names,
    mended,
    normalize_tool_names,
    open_calls,
    without_calls,
)
from kohakuterrarium.core.conversation.old_pictures import without_old_pictures
from kohakuterrarium.core.conversation.sent_prompt import (
    SentPrompt,
    added_tools,
    split_sent_prompt,
    with_sent_prompt,
    without_changes,
)
from kohakuterrarium.core.conversation.slips import (
    SLIPS_KEY,
    loaded_metadata,
    render_slips,
    slips_after_drop,
    slips_message,
)
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.core.loop.host import Loop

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


def _in_line(message: Message, before: Sequence[Message]) -> tuple[Any, ...]:
    """What a line has of ``message`` that stands behind ``before``."""
    functions = [call.get("function") or {} for call in message.tool_calls or ()]
    calls = [
        ToolCall(name, str(one.get("name") or ""), one.get("arguments"))
        for name, one in zip(call_names(message), functions)
    ]
    answers = answered_name(message, before) if message.role == "tool" else None
    return message.role, message, calls, answers


@dataclass
class ConversationConfig:
    """Configure how much of a conversation is kept."""

    max_messages: int = 0
    keep_system: bool = True


class Conversation:
    """The messages of one creature: a line, and what may be done with it.

    A message never changes. Whatever changes the conversation other than at its end
    makes a new line of the old one and takes that; whoever holds a :meth:`copy` keeps
    the messages it had. Every call has its answer directly behind it.

    The conversation of an agent that runs is the one of its :class:`Loop`, which puts
    what is said and answered into it.
    """

    def __init__(self, config: ConversationConfig | None = None):
        """Initialize an empty conversation with optional retention settings."""
        self.config = config or ConversationConfig()
        self.created_at = self.updated_at = datetime.now()
        # What the requests carry before the messages; None before the first one.
        self.sent: SentPrompt | None = None
        self._own_line = Line()
        self._loop: "Loop | None" = None
        # The same messages, for readers.
        self._messages: MessageList = []
        self._sealed = False
        # Its calls that the last request found without a fault.
        self._sound_calls: SoundCalls = {}
        self._history_token = object()
        # Hears of every change of the messages.
        self._watcher: Callable[[], None] | None = None
        # The messages as the session has them, and the number of the row that says so.
        self.origin: tuple[MessageList, int] | None = None

    @classmethod
    def of(
        cls, messages: Sequence[Message], config: ConversationConfig | None = None
    ) -> "Conversation":
        """A conversation of ``messages`` from elsewhere, without calls that lost
        their answers."""
        made = cls(config)
        given, made.sent = split_sent_prompt(mended(messages))
        for message in given:
            made._put(message)
        return made

    def copy(self) -> "Conversation":
        """Another conversation that goes on from the same messages."""
        made = Conversation(self.config)
        made._take(self)
        made._sealed = self._sealed
        return made

    def __deepcopy__(self, memo: dict[int, Any]) -> "Conversation":
        return self.copy()

    def watch(self, watcher: Callable[[], None] | None) -> None:
        """Have ``watcher`` called after every change of the messages, and by now."""
        self._watcher = watcher
        self._tell()

    @property
    def watcher(self) -> Callable[[], None] | None:
        return self._watcher

    @contextmanager
    def one_change(self) -> Iterator[None]:
        """What changes inside is told as one change, at the end."""
        watcher, self._watcher = self._watcher, None
        try:
            yield
        finally:
            self._watcher = watcher
            self._tell()

    def _tell(self) -> None:
        if self._watcher is not None:
            self._watcher()

    @property
    def line(self) -> Line:
        """The messages as the loop has them."""
        return self._own_line if self._loop is None else self._loop.line

    def _go_on_with(self, line: Line, messages: MessageList) -> None:
        self._messages = messages
        if self._loop is None:
            self._own_line = line
        else:
            self._loop.switch(line)

    def join_loop(self, loop: "Loop") -> None:
        """Change with ``loop``, which has the line of this conversation."""
        self._loop = loop

    def leave_loop(self) -> None:
        """Keep the messages as they are, without the loop."""
        self._own_line, self._loop = self.line.grow(slice(None)), None

    def follow(self, cut_short: Callable[[str, list[str]], Message | None]) -> None:
        """Take in what the loop has put behind the messages.

        ``cut_short`` gives the message for an answer that did not end, of its text and
        the ids of its calls, or None when nothing stays of it.
        """
        line, begun = self.line, len(self._messages)
        if len(line) == begun:
            return
        pieces: list[slice | LineMessage] = [slice(0, begun)]
        is_whole = True
        for at in range(begun, len(line)):
            message = line[at].content
            if isinstance(message, Message):
                pieces.append(slice(at, at + 1))
                self._messages.append(message)
                continue
            is_whole = False
            if line[at].role == "tool":
                # The end of a call that came with the messages and that nobody runs.
                answered = line[at].tool_call_id
                made = create_message("tool", message, tool_call_id=answered)
            else:
                named = [call.id for call in line[at].calls]
                made = cut_short(message or "", named)
            if made is not None:
                pieces.append(line[at].changed(content=made))
                self._messages.append(made)
        if not is_whole:
            self._go_on_with(line.grow(*pieces), self._messages)
        self.updated_at = datetime.now()
        self._tell()
        self._maybe_truncate()

    def _take(self, other: "Conversation") -> None:
        self._go_on_with(other.line.grow(slice(None)), list(other._messages))
        self.sent = other.sent
        self.created_at, self.updated_at = other.created_at, other.updated_at
        self.origin = other.origin
        self._tell()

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
        message = create_message(role, normalize_content_parts(content), **kwargs)  # type: ignore
        self.append_message(message)
        return message

    def append_message(self, message: Message) -> None:
        """Put ``message`` behind the others.

        Calls that have no answer by then go; an answer that no call waits for is not
        taken.
        """
        self.check_writable()
        if message.role == "tool":
            if answered_name(message, self._messages) not in self.line.open_calls:
                logger.warning("An answer without a call left out")
                return
        elif self.line.open_calls:
            self._regrow(self._without_open_calls())
        self._put(message)
        self.updated_at = datetime.now()
        self._tell()
        logger.debug("Message appended", role=message.role, messages=len(self))
        self._maybe_truncate()

    def _put(self, message: Message) -> None:
        one = _in_line(message, self._messages)
        if self._loop is None:
            self._own_line.add(*one)
            self._messages.append(message)
        else:
            grown = self.line.grow(slice(None), LineMessage(*one))
            self._go_on_with(grown, [*self._messages, message])

    def _regrow(self, pieces: Iterable[int | Message]) -> None:
        """Go on with a new line of messages of this one, by their places, and of others."""
        messages: MessageList = []
        found: list[slice | LineMessage] = []
        for piece in pieces:
            if isinstance(piece, Message):
                found.append(LineMessage(*_in_line(piece, messages)))
                messages.append(piece)
                continue
            last = found[-1] if found else None
            if isinstance(last, slice) and last.stop == piece:
                found[-1] = slice(last.start, piece + 1)
            else:
                found.append(slice(piece, piece + 1))
            messages.append(self._messages[piece])
        self._go_on_with(self.line.grow(*found), messages)
        self.updated_at = datetime.now()
        self._tell()

    def rebuild(self, pieces: Iterable[int | Message]) -> None:
        """Make the conversation of ``pieces``: places of its messages, and new messages."""
        self.check_writable()
        self._regrow(pieces)

    def replace(self, others: Mapping[int, Message]) -> None:
        """Put ``others`` in the places of the messages that stand there, which a sealed
        conversation allows too."""
        if others:
            self._regrow(others.get(at, at) for at in range(len(self)))

    def change(self, message: Message, **fields: Any) -> Message:
        """Give ``message``, as it stands now, these ``fields``; returns what it became.

        One that is not here any more is changed for the caller alone.
        """
        for at in range(len(self) - 1, -1, -1):
            if self._messages[at].is_same(message):
                other = changed(self._messages[at], **fields)
                self.replace({at: other})
                return other
        return changed(message, **fields)

    def _without_open_calls(self) -> MessageList:
        """The messages, but for the calls at the end that have no answer."""
        if not self.line.open_calls:
            return self._messages
        at, names = open_calls(self._messages)
        left = without_calls(self._messages[at], names)
        kept = [left] if left else []
        return [*self._messages[:at], *kept, *self._messages[at + 1 :]]

    def _maybe_truncate(self) -> None:
        """Truncate messages if message count limit exceeded."""
        if self.config.max_messages <= 0:
            return

        # System prompts remain at the front even when recent history is trimmed.
        system, others = [], []
        for at, message in enumerate(self._messages):
            is_kept = self.config.keep_system and message.role == "system"
            (system if is_kept else others).append(at)

        max_other = max(1, self.config.max_messages - len(system))
        if len(others) <= max_other:
            return
        rest = [self._messages[at] for at in others]
        start = min(len(others) - max_other, _round_start(rest))
        # The calls of these answers are gone.
        while start < len(others) and rest[start].role == "tool":
            start += 1
        self._regrow([*system, *others[start:]])
        logger.debug("Truncated by message count", kept=len(self))

    def unanswered_tool_call(self, tool_call_id: str | None) -> Message | None:
        """Return the current assistant announcement if this response slot is open."""
        if not tool_call_id or not self.line.open_calls:
            return None
        at, names = open_calls(self._messages)
        return self._messages[at] if tool_call_id in names else None

    def owes_tool_response(
        self, tool_call_id: str, announcement: Message | None
    ) -> bool:
        """Whether this particular announcement still owns an open response slot."""
        current = self.unanswered_tool_call(tool_call_id)
        return current is not None and current.is_same(announcement)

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
        whole = preserve_pending_tail
        given = self._messages if whole else self._without_open_calls()
        if include_metadata:
            given = with_sent_prompt(given, self.sent)
        sent = [m.as_sent() for m in given] if slips else given
        messages = normalize_tool_names(messages_to_dicts(sent))
        if include_metadata:
            for msg, serialized in zip(given, messages):
                if msg.metadata:
                    serialized["metadata"] = dict(msg.metadata)
        else:
            messages, notices = self._with_notices(given, messages, slips)
            if notices:
                messages = _coalesce_notices(messages, notices)
        if slips:
            messages = sendable_calls(messages, known_names, self._sound_calls)
        if slips:
            messages = [
                m
                for m in messages
                if m.get("role") != "assistant" or not says_nothing(m)
            ]
            messages = without_old_pictures(messages)
        return messages

    @staticmethod
    def _with_notices(
        given: MessageList, messages: list[dict[str, Any]], slips: bool
    ) -> tuple[list[dict[str, Any]], set[int]]:
        """Put slips into ``messages``; name the rows that join a user message beside."""
        rows: list[dict[str, Any]] = []
        notices: set[int] = set()
        for msg, serialized in zip(given, messages):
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
        self._regrow(range(index))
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
        kept = [m for m in self._messages if keep_system and m.role == "system"]
        self._regrow(without_changes(m, "") for m in kept)
        self.sent = None
        logger.debug("Conversation cleared", kept_messages=len(self._messages))

    def adopt_contents(self, other: "Conversation") -> None:
        """Go on with what ``other`` has now.

        Identity and retention config stay, so holders of this object keep a
        live conversation.
        """
        self.check_writable()
        self._history_token = object()
        self._take(other)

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

    @staticmethod
    def _deserialize_content(content: Any) -> MessageContent:
        """Deserialize message content from JSON.

        Accepts both the current nested shape and the legacy flat shape
        so sessions written before the normalization continue to load.
        """
        if content is None or isinstance(content, str):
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
                for msg in with_sent_prompt(self._messages, self.sent)
            ],
            "metadata": {
                "created_at": self.created_at.isoformat(),
                "updated_at": self.updated_at.isoformat(),
                "message_count": len(self),
                "total_chars": self.get_context_length(),
            },
        }
        return json.dumps(data, ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, json_str: str) -> "Conversation":
        """Deserialize conversation from JSON string."""
        data = json.loads(json_str)
        messages = [
            create_message(
                role=one["role"],
                content=cls._deserialize_content(one["content"]),
                name=one.get("name"),
                tool_call_id=one.get("tool_call_id"),
                tool_calls=one.get("tool_calls"),
                extra_fields=one.get("extra_fields") or {},
                metadata=loaded_metadata(one.get("metadata")),
            )
            for one in data.get("messages", [])
        ]
        conv = cls.of(messages)
        if "metadata" in data:
            conv.created_at = datetime.fromisoformat(data["metadata"]["created_at"])
            conv.updated_at = datetime.fromisoformat(data["metadata"]["updated_at"])
        return conv

    def __repr__(self) -> str:
        return (
            f"Conversation(messages={len(self)}, "
            f"context_chars={self.get_context_length()})"
        )
