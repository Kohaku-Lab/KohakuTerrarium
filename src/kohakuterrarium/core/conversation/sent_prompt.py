"""What the model was given as system prompt, and what it was told of it since.

A conversation has a :class:`SentPrompt` from the first request on; a saved one has it
with the system message. Slips of the source :data:`PROMPT` tell of later changes and
name the prompt they belong to, so the conversation itself says what holds for the
model, also after a rewind, on another branch and in a resumed session.
"""

import uuid
from dataclasses import asdict, dataclass, field, replace
from typing import Any

from kohakuterrarium.core.conversation.slips import SLIPS_KEY, placed_slips
from kohakuterrarium.llm.message import Message
from kohakuterrarium.prompt.sections import Section, digest

SENT_KEY = "sent_prompt"
PROMPT = "prompt"


@dataclass(frozen=True, slots=True)
class SentPrompt:
    """The system prompt, tools and pins of the requests of one conversation.

    ``sections`` holds ``[key, digest, label]`` and ``tools`` ``[name, digest]``.
    ``at`` is a time shortly before the newest request, which ``model`` answered.
    ``room`` is the context of a small one that its server told, 0 otherwise.
    """

    text: str
    model: str
    at: float
    sections: list[list[str]] = field(default_factory=list)
    tools: list[list[str]] = field(default_factory=list)
    native: list[str] = field(default_factory=list)
    pins: list[dict[str, Any]] = field(default_factory=list)
    room: int = 0
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def later(self, at: float) -> "SentPrompt":
        """The same prompt in a request made ``at`` a later time."""
        return replace(self, at=at)


@dataclass(slots=True)
class Told:
    """What holds for the model: the sent prompt and every change it read.

    A section is ``(digest, label)``, or ``None`` once it is gone. ``tools`` holds
    the schemas that came with a change, and ``off`` the names it may not call.
    ``schemas`` are the digests of tools described anew since, and ``former`` the
    schemas that the requests still carry of them.
    """

    sections: dict[str, tuple[str, str] | None]
    tools: dict[str, dict[str, Any]] = field(default_factory=dict)
    off: set[str] = field(default_factory=set)
    schemas: dict[str, str] = field(default_factory=dict)
    former: dict[str, dict[str, Any]] = field(default_factory=dict)
    changes: int = 0


def sent_prompt(conversation: Any) -> SentPrompt | None:
    """The record of ``conversation``; None before a request, or when its text is another."""
    record, message = conversation.sent, conversation.get_system_message()
    if record is None or message is None or not isinstance(message.content, str):
        return None
    return record if record.text == digest(message.content) else None


def with_sent_prompt(
    messages: list[Message], record: SentPrompt | None
) -> list[Message]:
    """``messages`` as they are saved, with ``record`` on the system message."""
    if record is None:
        return messages
    for at, message in enumerate(messages):
        if message.role == "system":
            saved = message.with_metadata(**{SENT_KEY: asdict(record)})
            return [*messages[:at], saved, *messages[at + 1 :]]
    return messages


def split_sent_prompt(
    messages: list[Message],
) -> tuple[list[Message], SentPrompt | None]:
    """Saved ``messages`` without the record of their prompt, and that record."""
    record, found = None, []
    for message in messages:
        if (saved := message.metadata.get(SENT_KEY)) is not None:
            message = message.with_metadata(**{SENT_KEY: None})
            record = record or _read(saved)
        found.append(message)
    return found, record


def _read(saved: Any) -> SentPrompt | None:
    try:
        return SentPrompt(**saved)
    except TypeError:
        return None


def without_changes(message: Message, keep: str) -> Message:
    """``message`` without the told changes that belong to another prompt than ``keep``."""
    slips = message.metadata.get(SLIPS_KEY) or []
    kept = [entry for entry in slips if not _belongs_elsewhere(entry, keep)]
    if len(kept) == len(slips):
        return message
    return message.with_metadata(**{SLIPS_KEY: kept or None})


def drop_changes(conversation: Any, keep: str) -> None:
    """Take out the told changes that belong to another prompt than ``keep``."""
    messages = conversation.get_messages()
    others = [
        without_changes(message, keep) if SLIPS_KEY in message.metadata else message
        for message in messages
    ]
    pairs = enumerate(zip(messages, others))
    conversation.replace({at: new for at, (old, new) in pairs if new is not old})


def forget_sent_prompt(conversation: Any) -> None:
    """Take the record and every told change out of ``conversation``."""
    conversation.sent = None
    drop_changes(conversation, "")


def _belongs_elsewhere(entry: list[Any], prompt_id: str) -> bool:
    info = entry[2] if len(entry) > 2 else {}
    if info.get("source") != PROMPT:
        return False
    return (info.get("meta") or {}).get("of") != prompt_id


def told_prompt(messages: list[Any], record: SentPrompt) -> Told:
    """What the model knows from ``record`` and the changes among ``messages``."""
    told = Told({key: (mark, label) for key, mark, label in record.sections})
    for message in messages:
        if SLIPS_KEY not in message.metadata:
            continue
        for slip in placed_slips(message.metadata):
            if slip.source != PROMPT or slip.meta.get("of") != record.id:
                continue
            told.changes += 1
            for key, state in (slip.meta.get("sections") or {}).items():
                told.sections[key] = tuple(state) if state else None
            for tool in slip.meta.get("tools") or ():
                told.tools[tool["name"]] = tool
            told.off = set(slip.meta.get("off") or ())
            told.schemas |= slip.meta.get("schemas") or {}
            told.former |= slip.meta.get("former") or {}
    return told


def added_tools(slips: list[list[Any]]) -> list[dict[str, Any]]:
    """The schemas of tools that the ``slips`` of one message give the model."""
    return [
        tool
        for entry in slips
        if len(entry) > 2 and entry[2].get("source") == PROMPT
        for tool in (entry[2].get("meta") or {}).get("tools") or ()
    ]


def section_marks(sections: list[Section]) -> list[list[str]]:
    """``sections`` as a :class:`SentPrompt` keeps them."""
    return [[one.key, one.digest, one.label] for one in sections]
