"""What ``kt gem`` says, in the language of the user."""

from typing import Any

from kohakuterrarium.cli.gem.words import connect, lines, refusals
from kohakuterrarium.laboratory.node.apart import words as node_words
from kohakuterrarium.studio.gems.talk import kinds
from kohakuterrarium.studio.gems.talk.kinds import LINKED, TROUBLE
from kohakuterrarium.utils.language import system_language
from kohakuterrarium.utils.template import values_of

_LANGUAGES = ("zh-TW", "zh-CN", "ja", "ko", "de")
REFUSALS = refusals.WORDS | node_words.WORDS
WORDS = connect.WORDS | kinds.WORDS | lines.WORDS | REFUSALS


def say(text: str, /, **values: Any) -> str:
    language = system_language()
    if language in _LANGUAGES:
        text = WORDS[text][_LANGUAGES.index(language)]
    return text.format(**values) if values else text


def refused(reason: str) -> str:
    """A reason that the server or its start gave, said to the user when it is known."""
    for known in REFUSALS:
        if (values := values_of(known, reason)) is not None:
            return say(known, **values)
    return reason


def why(told: dict[str, str]) -> str:
    """Why a Gem wakes, from its ``kind`` and ``text``."""
    return kinds.reason(told, say)


def trouble(told: dict[str, str]) -> str:
    """What kept a wake from its end, from its ``kind`` and ``text``."""
    known = TROUBLE.get(told["kind"])
    if known is None:
        return told["text"]
    return f"{say(known)} ({told['text']})" if told["text"] else say(known)


def linked(state: str) -> str:
    """How a chat app stands."""
    return say(LINKED[state]) if state in LINKED else state


__all__ = ["WORDS", "linked", "refused", "say", "trouble", "why"]
