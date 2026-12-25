"""What is wrong with a config file, in the languages of the user.

An error says it in English. That finished sentence is looked up here wherever a
person meets it, and stays English when nobody translated it.
"""

import re
from collections.abc import Callable, Collection
from functools import lru_cache

from kohakuterrarium.core.config.words import (
    checks,
    computer,
    files,
    kinds,
    notes,
    options,
    packages,
    parts,
    pieces,
    recipes,
    settings,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.outside.words import of_the_way
from kohakuterrarium.utils.wording.language import system_language
from kohakuterrarium.utils.wording.template import pattern_of, values_of

about_gone = deferred("kohakuterrarium.packages.gone:about_gone")

# the order of the translations of a sentence
LANGUAGES = ("zh-TW", "zh-CN", "ja", "ko", "de")
Table = dict[str, tuple[str, ...]]

_FIELD = re.compile(r"\{(\w+)\}")


def _ordered(table: Table) -> Table:
    """An example goes with any sentence, then the most particular one comes first."""

    def rank(sentence: str) -> tuple[bool, int]:
        return sentence.startswith("{said}"), len(_FIELD.sub("", sentence))

    return dict(sorted(table.items(), key=lambda one: rank(one[0]), reverse=True))


SENTENCES = _ordered(
    checks.WORDS
    | computer.WORDS
    | files.WORDS
    | kinds.WORDS
    | notes.WORDS
    | options.WORDS
    | packages.WORDS
    | parts.WORDS
    | recipes.WORDS
    | settings.WORDS
)
PIECES = _ordered(pieces.WORDS)

_SPACED_FIELD = re.compile(r"( ?)\{(\w+)\}( ?)")
# Languages that put a space only beside Latin letters and digits.
_UNSPACED = frozenset({"zh-TW", "zh-CN", "ja"})
_KEY = "|".join(
    [
        "`[^`]+`",
        r"[^\s`:]+",
        *(p for p in PIECES if p.startswith(("the ", "a ", "an "))),
    ]
)
# A text with no place before it.
_NO_PLACE = "(?:(?!: ).)+"
# What a field can hold, where that is not any text.
_SHAPES = {
    "key": _KEY,
    "name": "[^']+?",
    "line": r"\d+",
    "column": r"\d+",
    "where": r"[^\n]+",
    "class": r"[\w.]+",
    "entry": r"\S+",
    "setting": "[^`]+",
    "service": r"\S+",
    "path": _NO_PLACE,
    "context": _NO_PLACE,
    "cause": _NO_PLACE,
}
# No sentence about a config is longer.
_LONGEST = 2000
# A file, a creature in it, a part of that: more places are not named.
_PLACES = 5
# A field that holds a sentence, one that holds a piece, and one that may.
_SAID = frozenset({"said"})
# One that holds a sentence where KT has the words, else any text.
_REASON = frozenset({"why"})
# What the package of a plugin says in the languages it knows.
_BY_PACKAGE = frozenset({"instead"})
_PIECE = frozenset({"wanted", "part"})
_MAYBE = frozenset({"command", "given", "key", "needs", "hint", "why", "cause"})


@lru_cache(maxsize=None)
def _pattern(sentence: str) -> re.Pattern:
    return pattern_of(sentence, _SHAPES)


def _wide(letter: str) -> bool:
    """Whether ``letter`` is of a script written without spaces."""
    return letter > "\u2e80"


def _filled(words: str, values: dict[str, str], close: Collection[str]) -> str:
    """``words`` with ``values``; no space parts one named in ``close`` from its like."""

    def fill(field: re.Match) -> str:
        before, name, after = field.groups()
        value = values[name]
        if name in close:
            left, right = words[: field.start()][-1:], words[field.end() :][:1]
            before = "" if _wide(left) and _wide(value[0]) else before
            after = "" if _wide(value[-1]) and _wide(right) else after
        return f"{before}{value}{after}"

    return _SPACED_FIELD.sub(fill, words)


def _found(table: Table, text: str, language: str) -> str | None:
    """``text`` in ``language`` when ``table`` has it as a whole."""
    for sentence, others in table.items():
        if (match := _pattern(sentence).fullmatch(text)) is None:
            continue
        values, close = {}, set()
        for name, value in match.groupdict().items():
            if name in _SAID:
                value = translated(value, language)
            elif name in _BY_PACKAGE:
                value = about_gone(value, language)
            elif name in _PIECE or name in _MAYBE:
                piece = _found(PIECES, value, language)
                if piece is None and name in _PIECE:
                    break
                if piece is not None:
                    value = piece
                    close.add(name)
                elif name in _REASON:
                    value = translated(value, language)
            values[name] = value
        else:
            words = others[LANGUAGES.index(language)]
            return _filled(words, values, close if language in _UNSPACED else ())
    return None


def translated(text: str, language: str | None = None) -> str:
    """``text`` in ``language``, or in that of the terminal; unknown text stays."""
    return _translated(text, language or system_language())


@lru_cache(maxsize=512)
def _translated(text: str, language: str) -> str:
    if len(text) > _LONGEST:
        return text
    place = LANGUAGES.index(language) if language in LANGUAGES else None
    if way := of_the_way(text, place):
        said, rest = way
        return f"{said}\n{_translated(rest, language)}" if rest else said
    if place is None:
        return text
    if (whole := _found(SENTENCES, text, language)) is not None:
        return whole
    # The places before the sentence: a file, a creature in it.
    parts = text.split(": ")
    for i in range(1, min(len(parts), _PLACES + 1)):
        said = _found(SENTENCES, ": ".join(parts[i:]), language)
        if said is not None:
            places = [_found(PIECES, one, language) or one for one in parts[:i]]
            return ": ".join([*places, said])
    return text


def told(reason: str, known: Table, say: Callable[..., str]) -> str:
    """A finished English sentence in the language of the user.

    It is looked up in ``known``, then among what can be wrong with a config file.
    """
    for sentence in sorted(known, key=len, reverse=True):
        if (values := values_of(sentence, reason)) is not None:
            return say(sentence, **values)
    return translated(reason)


def in_all_languages(text: str) -> dict[str, str]:
    """``text`` in every language, empty when nobody translated it.

    English is among them where what helps comes with it.
    """
    if translated(text, LANGUAGES[0]) == text:
        return {}
    said = {language: translated(text, language) for language in LANGUAGES}
    english = translated(text, "en")
    return said | ({"en": english} if english != text else {})


__all__ = ["LANGUAGES", "PIECES", "SENTENCES", "in_all_languages", "told", "translated"]
