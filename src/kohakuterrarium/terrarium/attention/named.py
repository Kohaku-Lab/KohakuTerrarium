"""Whom a channel message names with ``@``."""

import re
from collections.abc import Iterable, Mapping

from kohakuterrarium.session.history.speaker import USER_NAMES

EVERYBODY = "all"

_CODE = re.compile(r"(`{3,}|~{3,}).*?(?:\1|\Z)|`[^`\n]*`", re.DOTALL)
_QUOTED = re.compile(r"^[ \t]*>.*$", re.MULTILINE)
# An address like a@b names nobody.
_AT = re.compile(r"(?<![A-Za-z0-9_.@/])@")
_WORD = re.compile(r"[A-Za-z0-9_]")
_A_NAME = re.compile(r"[^\W\d][\w-]*")


def _said(text: str) -> str:
    """``text`` without code and without what it quotes."""
    return _QUOTED.sub(" ", _CODE.sub(" ", text))


def _names_here(rest: str, name: str) -> bool:
    """Whether ``rest``, what follows an ``@``, begins with ``name`` as a whole."""
    if not name or not rest.startswith(name):
        return False
    after = rest[len(name) : len(name) + 1]
    # A word of Latin letters goes on; Chinese and the like may follow a name directly.
    return not (after and _WORD.match(name[-1]) and _WORD.match(after))


def names_in(text: str, known: Iterable[str]) -> tuple[set[str], list[str]]:
    """The names of ``known`` and :data:`EVERYBODY` that ``text`` calls, and what else
    stands after an ``@``; the user reads every channel and is left out there. Case does
    not count, and the longest name is meant."""
    found: set[str] = set()
    others: list[str] = []
    if "@" not in text:
        return found, others
    by_folded: dict[str, list[str]] = {EVERYBODY: []}
    for name in known:
        by_folded.setdefault(name.casefold(), []).append(name)
    folded = sorted(by_folded, key=len, reverse=True)
    said = _said(text)
    for at in _AT.finditer(said):
        rest = said[at.end() :]
        # Longer than any name, so that a long text is not folded for each mark.
        begin = rest[: len(folded[0]) + 8].casefold()
        called = next((name for name in folded if _names_here(begin, name)), None)
        if called is not None:
            written = by_folded[called] or [EVERYBODY]
            exact = [name for name in written if rest.startswith(name)]
            found.add((exact or written)[0])
        elif (word := _A_NAME.match(rest)) is not None:
            if word.group().casefold() not in USER_NAMES:
                others.append(word.group())
    return found, others


def meant_by(names: Mapping[str, tuple[str, Iterable[str]]]) -> dict[str, str]:
    """Which id each name means now.

    ``names`` has for each id what it is called and what it was called before. A former
    name counts while nobody else has it.
    """
    now: dict[str, str] = {}
    former: dict[str, set[str]] = {}
    for ident, (name, before) in names.items():
        now.setdefault(name, ident)
        for old in (ident, *before):
            former.setdefault(old, set()).add(ident)
    alone = {old: min(who) for old, who in former.items() if len(who) == 1}
    return {**alone, **now}


__all__ = ["EVERYBODY", "meant_by", "names_in"]
