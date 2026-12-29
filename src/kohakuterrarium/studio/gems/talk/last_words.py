"""Whether the last words of a wake say more than what it sent the user before them."""

import re
from collections.abc import Iterable

# Letters written without spaces are compared by pairs, others by whole words.
_PACKED = "\u3040-\u30ff\u3400-\u9fff\uac00-\ud7a3"
_WORDS = re.compile(rf"[{_PACKED}]+|[^\W_{_PACKED}]+")
_IS_PACKED = re.compile(rf"[{_PACKED}]")
_CLAUSES = re.compile(r"[\n，、；：。！？!?;:()（）「」“”]|[.,](?=\s|$)")
# A clause says something new when less than this part of it was sent.
_KNOWN_PART = 0.5


def _units(text: str) -> list[str]:
    units = []
    for word in _WORDS.findall(text.lower()):
        if len(word) > 1 and _IS_PACKED.match(word):
            units += [word[at : at + 2] for at in range(len(word) - 1)]
        else:
            units.append(word)
    return units


def says_more(words: str, sent: Iterable[str]) -> bool:
    """Whether a clause of ``words`` stands in none of the texts ``sent``."""
    known = {unit for text in sent for unit in _units(text)}
    for clause in _CLAUSES.split(words):
        units = _units(clause)
        if len(units) > 1 and sum(one in known for one in units) < (
            len(units) * _KNOWN_PART
        ):
            return True
    return False


__all__ = ["says_more"]
