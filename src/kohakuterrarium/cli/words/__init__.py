"""What the ``kt`` commands say, in the language of the user.

A sentence is written in English where it is said, and that sentence is its key in a
table. One without a translation is said in English.
"""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.cli.words import (
    audit,
    check,
    errors,
    link,
    notes,
    packages,
    serve,
    session,
    tunnel,
)
from kohakuterrarium.cli.words.help import commands, daily, gem, running, server
from kohakuterrarium.session.repair import words as damage
from kohakuterrarium.utils.language import system_language
from kohakuterrarium.utils.template import values_of

# the order of the translations of a sentence
LANGUAGES = ("zh-TW", "zh-CN", "ja", "ko", "de")
Table = dict[str, tuple[str, ...]]


def speaker(words: Table) -> Callable[..., str]:
    """Says sentences of ``words`` in the language of the user, filled in with values."""

    def say(text: str, /, **values: Any) -> str:
        language = system_language()
        if language in LANGUAGES and text in words:
            text = words[text][LANGUAGES.index(language)]
        return text.format(**values) if values else text

    return say


def told(reason: str, known: Table, say: Callable[..., str]) -> str:
    """A finished English sentence in the language of the user when ``known`` has it."""
    for sentence in sorted(known, key=len, reverse=True):
        if (values := values_of(sentence, reason)) is not None:
            return say(sentence, **values)
    return reason


HELP: Table = commands.WORDS | daily.WORDS | gem.WORDS | running.WORDS | server.WORDS
WORDS: Table = (
    HELP
    | audit.WORDS
    | check.WORDS
    | damage.WORDS
    | errors.WORDS
    | link.WORDS
    | notes.WORDS
    | packages.WORDS
    | serve.WORDS
    | session.WORDS
    | tunnel.WORDS
)
say = speaker(WORDS)

DAMAGE: Table = damage.WORDS

__all__ = ["DAMAGE", "HELP", "LANGUAGES", "WORDS", "say", "speaker", "told"]
