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
    packages,
    run,
    serve,
    session,
    tunnel,
    usage,
)
from kohakuterrarium.cli.words.help import commands, daily, gem, running, server
from kohakuterrarium.core.config import words as config_words
from kohakuterrarium.session import machine_words
from kohakuterrarium.session.repair import words as damage
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.computer import computer_refusal
from kohakuterrarium.utils.language import system_language
from kohakuterrarium.utils.template import values_of

said_reason = deferred("kohakuterrarium.builtins.command_words.turn_error:said_reason")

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
    """A finished English sentence in the language of the user.

    It is looked up in ``known``, then among what can be wrong with a config file.
    """
    for sentence in sorted(known, key=len, reverse=True):
        if (values := values_of(sentence, reason)) is not None:
            return say(sentence, **values)
    return config_words.translated(reason)


HELP: Table = commands.WORDS | daily.WORDS | gem.WORDS | running.WORDS | server.WORDS
WORDS: Table = (
    HELP
    | audit.WORDS
    | check.WORDS
    | damage.WORDS
    | errors.WORDS
    | link.WORDS
    | machine_words.WORDS
    | packages.WORDS
    | run.WORDS
    | serve.WORDS
    | session.WORDS
    | tunnel.WORDS
    | usage.WORDS
)
say = speaker(WORDS)
_REASONS: Table = (
    damage.WORDS | errors.WORDS | packages.WORDS | run.WORDS | session.WORDS
)


def reason(error: object) -> str:
    """Why a command did not work, in the language of the user where a table has it."""
    if isinstance(error, OSError):
        error = computer_refusal(error) or error
    said = told(str(error), _REASONS, say)
    return said_reason(said) if said == str(error) else said


__all__ = ["HELP", "LANGUAGES", "WORDS", "reason", "say", "speaker", "told"]
