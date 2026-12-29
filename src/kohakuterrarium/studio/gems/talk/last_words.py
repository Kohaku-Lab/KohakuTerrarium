"""Whether the last words of a wake say more than what it sent the user before them."""

import re
from collections.abc import Iterable

# Letters written without spaces are compared by pairs, others by whole words; a time, a
# date or a sum is one word.
_PACKED = "\u3040-\u30ff\u3400-\u9fff\uac00-\ud7a3"
_WORDS = re.compile(rf"\d+(?:[.,:/-]\d+)+|[{_PACKED}]+|[^\W_{_PACKED}]+")
_IS_PACKED = re.compile(rf"[{_PACKED}]")


def _units(text: str) -> set[str]:
    units = set()
    for word in _WORDS.findall(text.lower()):
        if len(word) > 1 and _IS_PACKED.match(word):
            units |= {word[at : at + 2] for at in range(len(word) - 1)}
        else:
            units.add(word)
    return units


def says_more(words: str, sent: Iterable[str]) -> bool:
    """Whether anything in ``words`` stands in none of the texts ``sent``."""
    return not _units(words) <= {unit for text in sent for unit in _units(text)}


__all__ = ["says_more"]
