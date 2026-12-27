"""
Define typed text, file, image, and conversation message structures.
"""

from copy import copy, deepcopy
from dataclasses import FrozenInstanceError, dataclass, field
from typing import Any, Literal, TypeVar

from kohakuterrarium.utils.wording.answered import answered_in, answered_line
from kohakuterrarium.utils.wording.carried import clean_text

Role = Literal["system", "user", "assistant", "tool"]

# Field of a request's user message: schemas of tools the model may call from there on.
# Only a provider whose ``takes_added_tools()`` is true gets such a request.
ADDED_TOOLS_KEY = "_kt_added_tools"
# Field of an assistant message: its content blocks as Anthropic sent them.
KT_CONTENT_KEY = "_kt_anthropic_content"


_T = TypeVar("_T")

# The dictionaries of a message.
_FIXED = ("metadata", "extra_fields")


class FixedDict(dict[str, Any]):
    """A ``dict`` that never changes; ``{**one, ...}`` and ``copy()`` give one to change."""

    __slots__ = ()

    def _refuse(self, *_args: Any, **_fields: Any) -> Any:
        raise TypeError("This dictionary never changes; make another one from it")

    __setitem__ = __delitem__ = __ior__ = _refuse
    clear = pop = popitem = setdefault = update = _refuse

    def __deepcopy__(self, memo: dict[int, Any]) -> dict[str, Any]:
        return {key: deepcopy(value, memo) for key, value in self.items()}

    def __reduce__(self) -> tuple[Any, ...]:
        return FixedDict, (dict(self),)


def changed(one: _T, **fields: Any) -> _T:
    """A message or part like ``one``, but with these ``fields``."""
    other = copy(one)
    for name, value in fields.items():
        if name in _FIXED and isinstance(one, Message):
            value = FixedDict(value or {})
        object.__setattr__(other, name, value)
    return other


def _ordered_like(fields: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
    """``values`` in the key order of ``fields``, whatever order a store gave them."""
    return {key: values[key] for key in (*fields, *values) if key in values}


def _part_wire(part: Any, fields: dict[str, Any]) -> dict[str, Any]:
    """Serialize typed fields together with persisted content-part extensions."""
    if not hasattr(part, "_persisted_fields"):
        return fields
    result = deepcopy(part._persisted_fields)
    initial = part._initial_fields
    for key, value in fields.items():
        if isinstance(value, dict):
            nested = result[key] = result.get(key) or {}
            for subkey, subvalue in value.items():
                if subkey in nested or subvalue != initial.get(key, {}).get(subkey):
                    nested[subkey] = subvalue
            if nested:
                result[key] = _ordered_like(value, nested)
            else:
                result.pop(key)
        elif key in result or value != initial.get(key):
            result[key] = value
    return _ordered_like(fields, result)


@dataclass
class TextPart:
    """Text content part for multimodal messages."""

    text: str
    type: Literal["text"] = "text"

    def to_dict(self) -> dict[str, Any]:
        """Convert to OpenAI API format."""
        return _part_wire(self, {"type": "text", "text": self.text})


@dataclass
class FilePart:
    """Custom file reference part resolved before LLM calls."""

    path: str | None = None
    name: str | None = None
    content: str | None = None
    mime: str | None = None
    data_base64: str | None = None
    encoding: Literal["utf-8", "base64"] | None = None
    is_inline: bool = False
    # Of a sound or a video, from which second on and how many; None for all of it.
    start: float | None = None
    seconds: float | None = None
    # What the model gets of it: its ``path`` on this machine and the ``parts``; also
    # ``whole``, all parts when these are cut for a small context, and for how
    # ``much``: the tokens, and whether the model sees.
    shown: dict[str, Any] | None = None
    type: Literal["file"] = "file"

    def to_dict(self) -> dict[str, Any]:
        part = {"start": self.start, "seconds": self.seconds}
        return _part_wire(
            self,
            {
                **({"shown": self.shown} if self.shown else {}),
                "type": "file",
                "file": {
                    "path": self.path,
                    "name": self.name,
                    "content": self.content,
                    "mime": self.mime,
                    "data_base64": self.data_base64,
                    "encoding": self.encoding,
                    "is_inline": self.is_inline,
                    **{key: value for key, value in part.items() if value},
                },
            },
        )


@dataclass
class ImagePart:
    """Image content with optional source metadata for display."""

    url: str
    detail: Literal["auto", "low", "high"] = "low"
    source_type: str | None = (
        None  # Identifies the display source, such as an attachment, emoji, or frame.
    )
    source_name: str | None = None  # Filename or source identifier shown to users.
    # The path the model was told for a picture that was given to a creature.
    place: str | None = None
    type: Literal["image_url"] = "image_url"

    def to_dict(self) -> dict[str, Any]:
        """Convert to OpenAI API format."""
        result = {
            "type": "image_url",
            "image_url": {
                "url": self.url,
                "detail": self.detail,
            },
        }
        if (
            self.source_type
            or self.source_name
            or self.place
            or getattr(self, "_persisted_fields", {}).get("meta")
        ):
            result["meta"] = {
                "source_type": self.source_type,
                "source_name": self.source_name,
                **({"place": self.place} if self.place else {}),
            }
        return _part_wire(self, result)

    def get_description(self) -> str:
        """Get human-readable description of the image source."""
        if self.source_type and self.source_name:
            return f"[{self.source_type}: {self.source_name}]"
        elif self.source_type:
            return f"[{self.source_type}]"
        return "[image]"


ContentPart = TextPart | ImagePart | FilePart
RawContentPart = dict[str, Any]


def content_part_from_dict(data: dict[str, Any]) -> ContentPart | None:
    """Convert a raw content-part dict into a typed ContentPart."""
    part_type = data.get("type")
    if part_type == "text":
        part = TextPart(text=data.get("text", ""))
    elif part_type == "image_url":
        img_data = data.get("image_url", {})
        meta = data.get("meta") or {}
        part = ImagePart(
            url=img_data.get("url", ""),
            detail=img_data.get("detail", "low"),
            source_type=meta.get("source_type"),
            source_name=meta.get("source_name"),
            place=meta.get("place"),
        )
    elif part_type == "file":
        file_data = data.get("file", {})
        part = FilePart(
            path=file_data.get("path"),
            name=file_data.get("name"),
            content=file_data.get("content"),
            mime=file_data.get("mime"),
            data_base64=file_data.get("data_base64"),
            encoding=file_data.get("encoding"),
            is_inline=bool(file_data.get("is_inline", False)),
            start=file_data.get("start"),
            seconds=file_data.get("seconds"),
            shown=data.get("shown"),
        )
    else:
        return None
    return changed(
        part, _initial_fields=part.to_dict(), _persisted_fields=deepcopy(data)
    )


def clean_content(content: Any) -> Any:
    """Message content whose text UTF-8 can hold; the same object when it is."""
    if isinstance(content, str):
        return clean_text(content)
    if not isinstance(content, list):
        return content
    parts = [_clean_part(part) for part in content]
    return parts if any(a is not b for a, b in zip(parts, content)) else content


def _clean_part(part: Any) -> Any:
    is_raw = isinstance(part, dict)
    if not is_raw and not isinstance(part, TextPart):
        return part
    text = part.get("text") if is_raw else part.text
    if not isinstance(text, str) or (cleaned := clean_text(text)) is text:
        return part
    if is_raw:
        return {**part, "text": cleaned}
    return changed(part, text=cleaned)


def says_nothing(message: dict[str, Any]) -> bool:
    """Whether a wire message is an answer without text, calls or provider state."""
    content = message.get("content")
    if message.get("role") != "assistant" or (
        isinstance(content, str) and content.strip()
    ):
        return False
    if any(
        value
        for key, value in message.items()
        if key not in ("role", "content", "name")
    ):
        return False
    if not isinstance(content, list):
        return not (content or "").strip()
    return all(
        part.get("type") == "text" and not (part.get("text") or "").strip()
        for part in content
    )


def normalize_content_parts(
    content: str | list[ContentPart | RawContentPart] | None,
) -> str | list[ContentPart] | None:
    """Normalize content into typed parts whose text UTF-8 can hold."""
    content = clean_content(content)
    if content is None or isinstance(content, str):
        return content

    parts: list[ContentPart] = []
    for item in content:
        if isinstance(item, (TextPart, ImagePart, FilePart)):
            parts.append(item)
        elif isinstance(item, dict):
            part = content_part_from_dict(item)
            if part is not None:
                parts.append(part)
    return parts


def content_parts_to_dicts(parts: list[ContentPart]) -> list[dict[str, Any]]:
    """Serialize typed or resumed raw content parts to wire dictionaries."""
    return [part if isinstance(part, dict) else part.to_dict() for part in parts]


def content_display_text(
    content: str | list[ContentPart | RawContentPart] | None,
) -> str:
    """Render content as display text, replacing non-text parts with short labels.

    String content passes through untouched. Multimodal content-part lists
    (e.g. web submissions persisted by ``create_user_input_event``) become
    plain text: text parts are joined with newlines, images render as
    ``[image]``-style descriptions, files as ``[file: <name>]``, and the message
    that this one answers as ``↳ <how it begins>``.
    """
    if content is None:
        return ""
    if isinstance(content, str):
        return content

    parts = normalize_content_parts(content)
    if not isinstance(parts, list):
        return ""

    lines: list[str] = []
    for part in parts:
        if isinstance(part, TextPart):
            if part.text:
                lines.append(part.text)
        elif isinstance(part, ImagePart):
            lines.append(part.get_description())
        elif (said := answered_in(part)) is not None:
            lines.append(answered_line(said))
        elif isinstance(part, FilePart):
            label = part.name or part.path or "file"
            lines.append(f"[file: {label}]")
    return "\n".join(lines)


# Non-standard fields are preserved separately so provider state survives round-trips.
_STANDARD_MESSAGE_KEYS = frozenset(
    {"role", "content", "name", "tool_call_id", "tool_calls"}
)

# Assistant fields carrying provider round-trip state through events and resume.
ASSISTANT_STATE_KEYS = (
    "reasoning_content",
    "reasoning_summary",
    "reasoning_details",
    "reasoning",
    "_kt_assistant_segments",
    "_kt_tool_call_extra",
)


@dataclass(frozen=True)
class FittedText:
    """Texts that stand for longer ones, by their place in the content of a message.

    ``known`` tells for which content and which limit they were made.
    """

    known: str
    texts: dict[int, str]


def _says_how(cls: type) -> type:
    """Have whoever sets a field of a message read how one is changed."""

    def refuse(self: Any, name: str, value: Any) -> None:
        raise FrozenInstanceError(
            f"A message never changes, so its {name!r} cannot be set; "
            f"conversation.change(message, {name}=...) puts another one in its place"
        )

    cls.__setattr__ = refuse
    return cls


@_says_how
@dataclass(frozen=True)
class Message:
    """Conversation message with multimodal content and provider-owned extra fields.

    It never changes, and has parts of its own: :func:`changed` gives another one that
    counts as the same message.
    """

    role: Role
    content: str | list[ContentPart]
    name: str | None = None
    tool_call_id: str | None = None
    tool_calls: list[dict[str, Any]] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    extra_fields: dict[str, Any] = field(default_factory=dict)
    # What the model gets of texts that its context has no room for; never saved.
    fitted: FittedText | None = field(default=None, repr=False, compare=False)
    # What a message has in common with the ones it was changed into.
    mark: object = field(default_factory=object, repr=False, compare=False)

    def __post_init__(self) -> None:
        for name in _FIXED:
            object.__setattr__(self, name, FixedDict(getattr(self, name) or {}))
        if isinstance(self.content, list):
            object.__setattr__(self, "content", [copy(part) for part in self.content])

    def __deepcopy__(self, memo: dict[int, Any]) -> "Message":
        return self

    def with_metadata(self, **known: Any) -> "Message":
        """This message with these entries of its metadata; None takes one out."""
        gone = {name for name, value in known.items() if value is None}
        both = {**self.metadata, **known}
        kept = {name: value for name, value in both.items() if name not in gone}
        return changed(self, metadata=kept)

    def is_same(self, other: "Message | None") -> bool:
        """Whether both are one message, whatever was changed on it since."""
        return other is not None and self.mark is other.mark

    def to_dict(self) -> dict[str, Any]:
        """Convert to OpenAI API format dict."""
        result: dict[str, Any] = {"role": self.role}

        if isinstance(self.content, str):
            result["content"] = self.content
        elif self.content is None:
            result["content"] = None
        else:
            result["content"] = content_parts_to_dicts(self.content)

        if self.name:
            result["name"] = self.name
        if self.tool_call_id:
            result["tool_call_id"] = self.tool_call_id
        if self.tool_calls:
            result["tool_calls"] = self.tool_calls

        # Extras are applied last but cannot overwrite canonical message fields.
        for k, v in (self.extra_fields or {}).items():
            if k in _STANDARD_MESSAGE_KEYS:
                continue
            result[k] = v
        return result

    def __content__(self) -> dict[str, Any]:
        """This message as :func:`saved_message` reads it."""
        row = self.to_dict()
        return {**row, "metadata": dict(self.metadata)} if self.metadata else row

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Message":
        """Deserialize a wire message while retaining provider-specific fields."""
        content = data.get("content", "")

        if isinstance(content, list):
            content = normalize_content_parts(content) or []

        extras = {k: v for k, v in data.items() if k not in _STANDARD_MESSAGE_KEYS}
        # Persistence metadata is internal and must never return to providers.
        extras.pop("metadata", None)

        return cls(
            role=data["role"],
            content=content,
            name=data.get("name"),
            tool_call_id=data.get("tool_call_id"),
            tool_calls=data.get("tool_calls"),
            extra_fields=extras,
        )

    def as_sent(self) -> "Message":
        """This message as the model gets it, with its overlong texts cut."""
        if self.fitted is None:
            return self
        texts = self.fitted.texts
        if isinstance(self.content, str):
            content = texts.get(0, self.content)
        else:
            content = [
                TextPart(text=texts[at]) if at in texts else part
                for at, part in enumerate(self.content)
            ]
        return changed(self, content=content, fitted=None)

    def get_text_content(self) -> str:
        """Extract text, joining text parts from multimodal content."""
        if isinstance(self.content, str):
            return self.content
        # Native tool-call assistant messages may legally carry ``None`` content.
        if not isinstance(self.content, list):
            return ""
        return "\n".join(
            part.text for part in self.content if isinstance(part, TextPart)
        )

    def has_images(self) -> bool:
        """Check if message contains image content."""
        if not isinstance(self.content, list):
            return False
        return any(isinstance(part, ImagePart) for part in self.content)

    def get_images(self) -> list[ImagePart]:
        """Get all image parts from the message."""
        if not isinstance(self.content, list):
            return []
        return [part for part in self.content if isinstance(part, ImagePart)]

    def is_multimodal(self) -> bool:
        """Check if message uses multimodal content format."""
        return isinstance(self.content, list)


@_says_how
@dataclass(frozen=True)
class SystemMessage(Message):
    """System message that sets up the conversation context."""

    role: Role = field(default="system", init=False)

    def __init__(self, content: str, **kwargs: Any):
        super().__init__(role="system", content=content, **kwargs)


@_says_how
@dataclass(frozen=True)
class UserMessage(Message):
    """User message supporting text and multimodal content."""

    role: Role = field(default="user", init=False)

    def __init__(
        self,
        content: str | list[ContentPart],
        name: str | None = None,
        **kwargs: Any,
    ):
        super().__init__(role="user", content=content, name=name, **kwargs)


@_says_how
@dataclass(frozen=True)
class AssistantMessage(Message):
    """Assistant message in the conversation."""

    role: Role = field(default="assistant", init=False)

    def __init__(self, content: str, name: str | None = None, **kwargs: Any):
        super().__init__(role="assistant", content=content, name=name, **kwargs)


@_says_how
@dataclass(frozen=True)
class ToolMessage(Message):
    """Tool result message supporting multimodal outputs."""

    role: Role = field(default="tool", init=False)

    def __init__(
        self,
        content: str | list[ContentPart],
        tool_call_id: str,
        name: str | None = None,
        **kwargs: Any,
    ):
        super().__init__(
            role="tool",
            content=content,
            tool_call_id=tool_call_id,
            name=name,
            **kwargs,
        )


MessageList = list[Message]

MessageContent = str | list[ContentPart]


def messages_to_dicts(messages: MessageList) -> list[dict[str, Any]]:
    """Convert a list of Messages to OpenAI API format.

    Handles both Message objects and raw dicts (e.g. from resumed sessions).
    """
    return [msg if isinstance(msg, dict) else msg.to_dict() for msg in messages]


def dicts_to_messages(dicts: list[dict[str, Any]]) -> MessageList:
    """Convert OpenAI API format dicts to Messages."""
    return [Message.from_dict(d) for d in dicts]


def create_message(
    role: Role,
    content: str | list[ContentPart],
    **kwargs: Any,
) -> Message:
    """Create the role-specific message type while preserving structured content."""
    match role:
        case "system":
            if isinstance(content, list):
                content = "\n".join(p.text for p in content if isinstance(p, TextPart))
            return SystemMessage(content, **kwargs)
        case "user":
            return UserMessage(content, **kwargs)
        case "assistant":
            # Keep non-text parts structured so generated media survives persistence.
            if isinstance(content, list):
                if any(not isinstance(p, TextPart) for p in content):
                    return AssistantMessage(content, **kwargs)
                content = "\n".join(p.text for p in content)
            return AssistantMessage(content, **kwargs)
        case "tool":
            if "tool_call_id" not in kwargs:
                raise ValueError("ToolMessage requires tool_call_id")
            return ToolMessage(content, **kwargs)
        case _:
            return Message(role=role, content=content, **kwargs)


def saved_message(row: dict[str, Any]) -> Message:
    """The message of a saved ``row``: its wire form, with its metadata beside it."""
    return create_message(
        row.get("role", "user"),
        normalize_content_parts(deepcopy(row.get("content", ""))),
        name=row.get("name") or None,
        tool_call_id=row.get("tool_call_id") or None,
        tool_calls=deepcopy(row.get("tool_calls")) or None,
        metadata=deepcopy(row.get("metadata")) or {},
        extra_fields={
            key: deepcopy(value)
            for key, value in row.items()
            if key not in _STANDARD_MESSAGE_KEYS and key != "metadata"
        },
    )


def make_multimodal_content(
    text: str,
    images: list[ImagePart] | None = None,
    prepend_images: bool = False,
) -> str | list[ContentPart]:
    """Return plain text unless images require multimodal content."""
    if not images:
        return text

    text_part = TextPart(text=text)
    if prepend_images:
        return [*images, text_part]
    return [text_part, *images]


def coalesce_user_contents(contents: list[Any]) -> Any:
    """Concatenate N user-input contents into one ``role=user`` message
    body suitable for ``Conversation.append``.

    Plain-text-only lists join with a blank line between entries so
    the LLM sees separate messages without ambiguous run-together.
    Mixed-modal lists (any entry that's a content-parts list) build
    a single content-parts array with text separators between entries.
    A single entry passes through verbatim so the common case stays
    cheap.
    """
    return join_user_contents(contents)[0]


def join_user_contents(contents: list[Any]) -> tuple[Any, list[int]]:
    """Return the body of ``coalesce_user_contents`` and where each entry starts.

    A start is a character offset in a text body and a part index in a parts list.
    """
    if len(contents) == 1:
        return contents[0], [0]
    starts: list[int] = []
    if all(isinstance(c, str) for c in contents):
        body = ""
        for c in contents:
            if c and body:
                body += "\n\n"
            starts.append(len(body))
            body += c
        return body, starts
    # Mixed-modal — flatten into one content-parts list with text
    # separators between entries so a downstream provider sees them
    # as one logical user turn. Entries arrive as dicts (web POST) or
    # typed ContentPart instances (normalize_content_parts) — round-
    # trip through ``content_parts_to_dicts`` so neither shape is
    # silently dropped.
    parts: list[dict] = []
    for idx, c in enumerate(contents):
        if idx > 0:
            parts.append({"type": "text", "text": "\n\n"})
        starts.append(len(parts))
        if isinstance(c, str):
            parts.append({"type": "text", "text": c})
        elif isinstance(c, list):
            parts.extend(p for p in content_parts_to_dicts(c) if isinstance(p, dict))
    return parts, starts
