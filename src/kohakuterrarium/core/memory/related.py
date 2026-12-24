"""Which notes may be out of date once another one is written."""

import re
from collections import Counter
from collections.abc import Iterable

from kohakuterrarium.core.memory.model import NoteChange

_LATIN = re.compile(
    r"[^\W\d_\u3040-\u9fff\uac00-\ud7af][^\W\u3040-\u9fff\uac00-\ud7af]+"
)
_EAST = re.compile(r"[\u3040-\u9fff\uac00-\ud7af]{2,}")
# A name inside a sentence: with a capital letter, or with a digit in it.
_NAME = re.compile(
    r"(?<![.!?:\n] )(?<!^)\b(?:[A-Z][^\W\d_]{2,}|[A-Za-z]+\d\w*)\b", re.M
)
# How much of a note is looked at.
_CHARS = 20_000
_MIN_SHARED = 3
_MIN_LETTERS = 4
_COMMON_FROM = 3
_COMMON_PART = 0.1


def _words(text: str) -> set[str]:
    text = text[:_CHARS]
    words = {w.casefold() for w in _LATIN.findall(text) if len(w) >= _MIN_LETTERS}
    for run in _EAST.findall(text):
        words |= {run[i : i + 2] for i in range(len(run) - 1)}
    return words


def related(note: NoteChange, others: Iterable[NoteChange]) -> list[NoteChange]:
    """The ``others`` that speak of what ``note`` speaks of, the nearest first.

    They share words that few notes have, or the name of one begins like the other.
    """
    known = {other.name: other for other in others if other.name != note.name}
    words = {name: _words(f"{name}\n{o.text}") for name, o in known.items()}
    count = Counter(word for found in words.values() for word in found)
    common = max(_COMMON_FROM, len(known) * _COMMON_PART)
    own = {w for w in _words(f"{note.name}\n{note.text}") if count[w] <= common}
    scores = {}
    for name, found in words.items():
        score = len(own & found)
        short, long = sorted((name.casefold(), note.name.casefold()), key=len)
        if len(short) >= _MIN_LETTERS and long.startswith(short):
            score += _MIN_SHARED
        if score >= _MIN_SHARED:
            scores[name] = score
    return [known[name] for name in sorted(scores, key=scores.get, reverse=True)]


def replaced_names(before: str, now: str) -> list[str]:
    """Names that stood in the text ``before`` and stand nowhere in ``now``."""
    names = dict.fromkeys(_NAME.findall(before[:_CHARS]))
    return [name for name in names if name not in now]


def naming(name: str, others: Iterable[NoteChange]) -> list[NoteChange]:
    """The ``others`` in which ``name`` stands, in small letters too."""
    look = re.compile(rf"(?<![^\W_]){re.escape(name)}(?![^\W_])", re.IGNORECASE)
    return [other for other in others if look.search(other.text or "")]
