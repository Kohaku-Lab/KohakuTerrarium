"""Find the sticker for a mood or a few words, in any language."""

import math
import re
import unicodedata
import zlib
from collections import Counter

from kohakuterrarium.stickers.pack import Sticker

# Words that say nothing about a picture.
_EMPTY = frozenset(
    "a an and are at be but for i in is it its me my of on or she so the this to up very "
    "with you your am bin das der die du ein eine einen es ich ist mein mit sehr sie und "
    "von zu sticker".split()
)
# A script without spaces between words.
_DENSE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af々ー]+")
_WORD = re.compile(r"[^\W\d_]+")
_ENDINGS = ("ingly", "ing", "edly", "ed", "ies", "es", "s", "en", "er", "e", "y")
SHORTEST = 3
# What a word is worth that stands only in the words of the picture, not in ``find``.
SEEN = 0.6
# How much of the words must be known when they are found only there.
MOST = 0.5
# A sticker of the own figure is taken when it fits at least so well as this part of the best.
OWN = 0.45
CLOSE = 0.92


class Finder:
    """An index over some stickers."""

    def __init__(self, stickers: list[Sticker]) -> None:
        self._stickers = stickers
        self._terms = [_weights(one) for one in stickers]
        count = Counter(term for terms in self._terms for term in terms)
        self._rare = {
            term: math.log(1 + len(stickers) / times) for term, times in count.items()
        }

    def best(self, words: str, look: str = "") -> Sticker | None:
        """The one that fits ``words`` best, None when none does; the same each time."""
        asked = _terms(words)
        known = sum(self._rare.get(term, 0) for term in asked)
        if not known:
            return None
        rows = []
        for sticker, terms in zip(self._stickers, self._terms, strict=True):
            hits = [term for term in asked if term in terms]
            points = sum(self._rare[term] * terms[term] for term in hits)
            is_found = any(terms[term] > SEEN for term in hits)
            if is_found or (hits and len(hits) >= MOST * len(asked)):
                rows.append((points, sticker))
        if not rows:
            return None
        most = max(points for points, _ in rows)
        own = [row for row in rows if look in row[1].who and row[0] >= OWN * most]
        rows = own or rows
        most = max(points for points, _ in rows)
        close = [sticker for points, sticker in rows if points >= CLOSE * most]
        return close[zlib.crc32(words.encode()) % len(close)]


def _weights(sticker: Sticker) -> dict[str, float]:
    """The terms of a sticker; what stands first in ``find`` weighs most."""
    weights: dict[str, float] = {}
    for says in sticker.says.values():
        weights |= dict.fromkeys(_terms(says), SEEN)
    count = len(sticker.find)
    for number, phrase in enumerate(sticker.find):
        weight = 2 - number / count
        for term in _terms(phrase):
            if weights.get(term, 0) < weight:
                weights[term] = weight
    return weights


def _terms(text: str) -> list[str]:
    """Words without their endings; pairs of characters where no space parts words."""
    text = unicodedata.normalize("NFKC", text).casefold()
    found: dict[str, None] = {}
    for run in _DENSE.findall(text):
        pairs = [run[at : at + 2] for at in range(len(run) - 1)]
        found |= dict.fromkeys(pairs or [run])
    for word in _WORD.findall(_DENSE.sub(" ", _plain(text))):
        if word not in _EMPTY:
            found[_stem(word)] = None
    return list(found)


def _plain(text: str) -> str:
    """Latin letters without their accents."""
    parts = unicodedata.normalize("NFD", text.replace("ß", "ss"))
    return "".join(part for part in parts if not unicodedata.combining(part))


def _stem(word: str) -> str:
    for ending in _ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= SHORTEST:
            return word[: -len(ending)]
    return word


__all__ = ["Finder"]
