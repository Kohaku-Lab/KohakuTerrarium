"""The names a recording may hold, as the models take them.

They make the greatest difference: a model writes ``Karyo`` or ``rebase`` as it is when
it was told the word, and something that sounds like it when it was not.
"""

import re
from collections.abc import Iterable

# As many as every model reads without losing the recording over them.
MOST = 200
_LONGEST = 60
# Nobody says so many neighbours of the list one after the other.
_IN_A_ROW = 4
_LETTERS = re.compile(r"\w+")
_CHINESE = "以下的話夾雜英文，可能會提到："
_OTHERS = "Glossary: "


def tidy(words: Iterable[object], most: int = MOST) -> tuple[str, ...]:
    """The words once each, in their order, without what no model can use."""
    kept: dict[str, str] = {}
    for word in words:
        # A line break or an angle bracket makes a service refuse the whole request.
        clean = re.sub(r"[<>\s]+", " ", str(word or "")).strip(" ,、")
        if 1 < len(clean) <= _LONGEST:
            kept.setdefault(clean.casefold(), clean)
        if len(kept) == most:
            break
    return tuple(kept.values())


def as_prompt(words: Iterable[str], language: str, tokens: int) -> str:
    """The words as the text that comes before the recording, in at most ``tokens``.

    The models of the Whisper family go on in the manner of this text.
    """
    is_chinese = language.lower().startswith("zh")
    before = _CHINESE if is_chinese else _OTHERS
    after = "。" if is_chinese else "."
    taken, left = [], tokens - _tokens(before + after)
    for word in words:
        left -= _tokens(word) + 1
        if left < 0:
            break
        taken.append(word)
    if not taken:
        return ""
    return before + ("、" if is_chinese else ", ").join(taken) + after


def _tokens(text: str) -> int:
    """At most how many tokens ``text`` has: names are cut into short pieces."""
    return (
        sum(1 if ord(one) > 0x2FF else 0 for one in text) * 2
        + (sum(1 for one in text if ord(one) <= 0x2FF) + 1) // 2
    )


def is_echo(text: str, words: Iterable[str]) -> bool:
    """Whether a model only repeated the names, as some do with a recording in which
    hardly anything is said."""
    names = [_LETTERS.findall(word.casefold()) for word in words]
    known = {part for name in names for part in name}
    text = text.strip().removeprefix(_CHINESE).removeprefix(_OTHERS.strip())
    said = _LETTERS.findall(text.casefold())
    if len(said) < 6 or not known.issuperset(said):
        return False
    listed = " ".join(part for name in names for part in name)
    return " ".join(said) in listed


def recites(text: str, words: Iterable[str]) -> bool:
    """Whether a model wrote a stretch of the names, in their order, into what was said."""
    said = f" {' '.join(_LETTERS.findall(text.casefold()))} "
    names = [" ".join(_LETTERS.findall(word.casefold())) for word in words]
    return any(
        f" {' '.join(names[at : at + _IN_A_ROW])} " in said
        for at in range(len(names) - _IN_A_ROW + 1)
    )


__all__ = ["MOST", "as_prompt", "is_echo", "recites", "tidy"]
