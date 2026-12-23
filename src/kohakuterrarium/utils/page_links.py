"""Addresses of places in the KT page, such as ``/?open=settings/models/models``.

The page opens them itself (``features/shell/places/places.js``). Where no page is, a
link to one is only its words.
"""

import re

ADDRESS = "/?open="
_OPEN = re.escape(ADDRESS)
_LINK = re.compile(rf"\[([^\[\]\n]*)\]\({_OPEN}[^\s()]*\)")
# The end of a text that may still become such a link.
_BEGINNING = "|".join(re.escape(ADDRESS[:n]) for n in range(len(ADDRESS), -1, -1))
_UNFINISHED = re.compile(
    rf"\[[^\[\]\n]{{0,80}}(?:\](?:\((?:{_OPEN}[^\s()]*|{_BEGINNING}))?)?$"
)


def page_address(place: str) -> str:
    """The address of a place: ``settings/SECTION/CARD``, ``library/installed``."""
    return ADDRESS + place


def links_as_words(text: str, *, final: bool = True) -> str:
    """``text`` with the words of such links alone.

    A text that still grows (``final`` false) ends before what may become one.
    """
    if not final:
        text = _UNFINISHED.sub("", text)
    return _LINK.sub(r"\1", text)


__all__ = ["links_as_words", "page_address"]
