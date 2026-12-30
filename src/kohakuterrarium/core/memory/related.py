"""Which notes may be out of date once another one is written."""

import re
from collections import Counter
from collections.abc import Iterable, Iterator

from kohakuterrarium.core.memory.model import NoteChange

_LATIN = re.compile(
    r"[^\W\d_\u3040-\u9fff\uac00-\ud7af][^\W\u3040-\u9fff\uac00-\ud7af]+"
)
_EAST = re.compile(r"[\u3040-\u9fff\uac00-\ud7af]{2,}")
# A name inside a sentence: with a capital letter, or with a digit in it.
_NAME = re.compile(
    r"(?<![.!?:\n] )(?<!^)\b(?:[A-Z][^\W\d_]{2,}|[A-Za-z]+\d\w*)\b", re.M
)
# A number with its word, such as "40 boats", "May 18" or "3月18日", and a path or address.
_FACT = re.compile(
    r"(?<![\w.])(?:\d+\s?[\u3040-\u9fff\uac00-\ud7af])+"
    r"|(?<![\w.])\d+(?:[.,:]\d+)*\s?[A-Za-z\u00c0-\u024f]{2,}"
    r"|(?<![\w./:@\\-])(?=[\d./:@\\-]*[A-Za-z_])[\w-]+(?:[./:@\\]+[\w-]+)+",
    re.ASCII,
)
_NUMBERED = re.compile(r"\b[A-Za-z\u00c0-\u024f]{3,}\s\d+(?:[.,:]\d+)*", re.ASCII)
_EAST_OR_SIGN = r"[^\W_\u3040-\u9fff\uac00-\ud7af]"
# How much of a note is looked at.
_CHARS = 20_000
# The longest word looked at before a name; writing without spaces has longer ones.
_WORD = 60
_MIN_SHARED = 3
# Of how many replaced names it is told where they still stand.
MAX_REPLACED = 3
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


def _names(text: str) -> list[str]:
    text = text[:_CHARS]
    found = (look.findall(text) for look in (_NAME, _FACT, _NUMBERED))
    return list(dict.fromkeys(name for names in found for name in names))


def replaced_names(before: str, now: str) -> list[str]:
    """What ``now`` no longer says of ``before``: names, numbers with their word, paths.

    A name that another one took the place of counts too, though ``now`` may still
    tell of it: SQLite in "with SQLite" and "with Postgres, SQLite was slow".
    """
    old = _names(before)
    new = [name for name in _names(now) if name not in before]
    return [n for n in old if n not in now or _displaced(n, before, now, new)]


def _displaced(name: str, before: str, now: str, new: list[str]) -> bool:
    """Whether one of the ``new`` names stands behind the word ``name`` stood behind."""
    for left in _words_before(name, before):
        if left in now and any(f"{left}{one}" in now for one in new):
            return f"{left}{name}" not in now
    return False


def _words_before(name: str, text: str) -> Iterator[str]:
    """What stands before each ``name`` up to the last space, with a space between them."""
    at = text.find(name)
    while at >= 0:
        near = text[max(0, at - _WORD) : at]
        word = near[:-1] if near[-1:].isspace() else near
        found = (word.split() or [""])[-1] if word[-1:].strip() else ""
        if any(sign.isalnum() or sign == "_" for sign in found):
            yield found + near[len(word) :]
        at = text.find(name, at + len(name))


def naming(name: str, others: Iterable[NoteChange]) -> list[NoteChange]:
    """The ``others`` in which ``name`` stands, in small letters too."""
    look = re.compile(
        rf"(?<!{_EAST_OR_SIGN}){re.escape(name)}(?!{_EAST_OR_SIGN})", re.IGNORECASE
    )
    return [other for other in others if look.search(other.text or "")]


def out_of_date(
    before: str, now: NoteChange, notes: Iterable[NoteChange]
) -> list[tuple[str, list[NoteChange]]]:
    """What ``now`` replaced and other ``notes`` still say, with those notes."""
    others = [note for note in notes if (note.name, note.where) != _place(now)]
    names = replaced_names(before, now.text or "")
    left = [name for name in names if name not in (now.text or "")]
    found = [
        (name, naming(name, [now, *others] if name in left else others))
        for name in names
    ]
    return [(name, still) for name, still in found if still][:MAX_REPLACED]


def _place(note: NoteChange) -> tuple[str, str]:
    return note.name, note.where
