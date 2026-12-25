"""What the plain terminal and the notes of a session say, in the language of the user.

A sentence is written in English where it is said, and that sentence is its key here. One
that is not here is looked up among the words of the built-in slash commands.
"""

from typing import Any

from kohakuterrarium.builtins.command_words import translations
from kohakuterrarium.builtins.plain_words import asked, notes, typed
from kohakuterrarium.utils.wording.language import system_language
from kohakuterrarium.utils.wording.sentences import speaker

TABLES = (typed, notes, asked)
WORDS = typed.WORDS | notes.WORDS | asked.WORDS
_said = speaker(WORDS)


def say(sentence: str, /, **values: Any) -> str:
    """``sentence`` in the language of the user, filled in with ``values``."""
    if sentence not in WORDS:
        sentence = translations(sentence).get(system_language(), sentence)
    return _said(sentence, **values)


def many(n: int, one: str, more: str, /, **values: Any) -> str:
    """``one`` or ``more``, whichever fits the number ``{n}``."""
    return say(one if n == 1 else more, n=n, **values)


__all__ = ["TABLES", "WORDS", "many", "say"]
