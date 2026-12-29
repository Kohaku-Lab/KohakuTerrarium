"""Who said the text a creature was given, and what: without the frame around it."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from kohakuterrarium.core.conversation.locator import INBOUND_KIND
from kohakuterrarium.core.jobs.job import without_job_list
from kohakuterrarium.modules.trigger.channel_text import (
    channel_senders,
    said_in_channel,
)
from kohakuterrarium.skills.user_slash import typed_line

# The names the user writes to a channel under.
USER_NAMES = frozenset({"human", "user"})
DIRECT = "direct"
WIRE = "output-wire"
CHANNEL = "channel"
# What a timer, a job or anything else without a name brought.
EVENT = "event"

_FROM = re.compile(
    r"\s*\[(?P<way>direct|output-wire) from (?P<by>[^\]\n]*?)"
    r"(?:, an agent outside KT)?\](?:\s+|$)"
)
_EVENT = re.compile(
    r"\s*\[(?:(?:Sub-agent|Tool|Trigger) [^\]\n]*|trigger fired: [^\]\n]*|drive_\w+|timer|idle"
    r"|context_update|channel_message|creature_output|monitor|startup"
    r"|The server restarted while [^\]\n]*)\](?:\s+|$)"
)
_BEGINS = re.compile(
    r"\[(?:direct from |output-wire from |Channel '|The server restarted while )"
)
_NEXT = re.compile(rf"\n\s*\n(?={_BEGINS.pattern})")
_NOTES = re.compile(
    r"(?:^|\n+)\[(?:Note: the sender |Your written answer is sent back to |"
    r"Known files with these names: |Files in the folder of |"
    r"they see your answer when you send it: |"
    r"[^\]\n]* is on another machine, )[^\n]*\]\s*$"
)
# Longer texts are few and would take much memory.
KEPT_CHARS = 2000
_SIGNAL = "(turn-end signal, no content)"


@dataclass(frozen=True)
class Said:
    """Words given to a creature; ``way`` is "" when the user wrote them."""

    text: str
    by: str = ""
    way: str = ""

    @property
    def by_user(self) -> bool:
        return not self.way


def said_in(text: str, *, inbound: bool = False) -> Said:
    """Who said ``text`` and what; ``inbound`` when it is known that nobody typed it.

    What several said at once is the user's words when the user is among them, else
    the words of all with every name.
    """
    if len(text) > KEPT_CHARS:
        return _said_in(text, inbound)
    return _kept_said_in(text, inbound)


def _said_in(text: str, inbound: bool) -> Said:
    text = without_job_list(text).strip()
    pieces = [_one(piece) for piece in _NEXT.split(text)]
    if inbound and pieces[0].by_user and not channel_senders(text):
        pieces[0] = Said(pieces[0].text, "", EVENT)
    own = [one for one in pieces if one.by_user]
    names = dict.fromkeys(one.by for one in pieces if one.by and not own)
    words = (one.text for one in own or pieces)
    way = "" if own else pieces[0].way
    return Said("\n\n".join(filter(None, words)), ", ".join(names), way)


# A list reads the same prompts of a long conversation again with each change.
_kept_said_in = lru_cache(maxsize=4096)(_said_in)


def _one(text: str) -> Said:
    """One message as it was delivered."""
    text = text.strip()
    if senders := channel_senders(text):
        words = said_in_channel(text)
        if USER_NAMES.issuperset(senders):
            return Said(words)
        return Said(words, ", ".join(dict.fromkeys(senders)), CHANNEL)
    if found := _FROM.match(text):
        words = _without_notes(text[found.end() :]).removeprefix(_SIGNAL).strip()
        return Said(words, found["by"], found["way"])
    if found := _EVENT.match(text):
        return Said(text[found.end() :].strip(), "", EVENT)
    return Said(typed_line(text))


def with_breaks(content: Any) -> Any:
    """Message content in which every part that another one said begins a new message."""
    if not isinstance(content, list):
        return content
    return [
        (
            {**part, "text": f"\n\n{part['text']}"}
            if isinstance(part, Mapping)
            and isinstance(part.get("text"), str)
            and _BEGINS.match(part["text"])
            else part
        )
        for part in content
    ]


def said_in_message(message: Mapping[str, Any], text: str) -> Said:
    """:func:`said_in` of ``text``, the content of a saved message."""
    metadata = message.get("metadata")
    kind = metadata.get("kind") if isinstance(metadata, Mapping) else None
    return said_in(text, inbound=kind == INBOUND_KIND)


def _without_notes(text: str) -> str:
    while (shorter := _NOTES.sub("", text)) != text:
        text = shorter
    return text


__all__ = [
    "CHANNEL",
    "DIRECT",
    "EVENT",
    "USER_NAMES",
    "WIRE",
    "Said",
    "said_in",
    "said_in_message",
    "with_breaks",
]
