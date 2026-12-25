"""What ``kt gems`` and ktui say about Gems, in the language of the user."""

from typing import Any

from kohakuterrarium.studio.gems.words import connect, lines, refusals
from kohakuterrarium.core.config.words import told as said_of
from kohakuterrarium.builtins.command_words import away
from kohakuterrarium.hosting import stopped_words as node_words
from kohakuterrarium.studio.gems.talk import kinds
from kohakuterrarium.studio.gems.talk.kinds import LINKED, TROUBLE
from kohakuterrarium.terrarium.service.node import words as unanswered_words
from kohakuterrarium.utils.wording.language import system_language
from kohakuterrarium.utils.wording.sentences import speaker

REFUSALS = refusals.WORDS | node_words.WORDS | unanswered_words.WORDS | away.WORDS
WORDS = connect.WORDS | kinds.WORDS | lines.WORDS | REFUSALS


say = speaker(WORDS)


def refused(reason: str) -> str:
    """A reason that the server or its start gave, said to the user when it is known."""
    return said_of(reason, REFUSALS, say)


def problem(told: dict[str, Any], app: dict[str, Any] | None = None) -> str:
    """What a chat app refuses, in the words its package has for it, else in those of KT."""
    known = (app or {}).get("errors_i18n", {}).get(system_language(), {})
    text = known.get(told.get("key"))
    if text is None:
        return refused(told["text"])
    for name, value in told["values"].items():
        text = text.replace(f"{{{name}}}", str(value))
    return text


def why(told: dict[str, str]) -> str:
    """Why a Gem wakes, from its ``kind`` and ``text``."""
    return kinds.reason(told, say)


def trouble(told: dict[str, str]) -> str:
    """What kept a wake from its end, from its ``kind`` and ``text``."""
    known = TROUBLE.get(told["kind"])
    if known is None:
        return told["text"]
    return f"{say(known)} ({told['text']})" if told["text"] else say(known)


def a_month(told: dict[str, Any], rhythm: str) -> str:
    """What a Gem uses in a month."""
    return kinds.a_month(told, rhythm, say)


def linked(state: str) -> str:
    """How a chat app stands."""
    return say(LINKED[state]) if state in LINKED else state


__all__ = ["WORDS", "a_month", "linked", "problem", "refused", "say", "trouble", "why"]
