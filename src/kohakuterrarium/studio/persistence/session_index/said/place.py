"""Where in a session the words of a search were said."""

from bisect import bisect_right
from collections import Counter
from collections.abc import Sequence
from typing import Any

from kohakuterrarium.session.pearls.words import closest, passage
from kohakuterrarium.session.search.query import searched_words, typing_expressions
from kohakuterrarium.studio.persistence.session_index.said.table import (
    SaidHit,
    SaidTable,
)

# What a list shows of a session, and how much of a longer text.
_CALLED = ("title", "summary", "terrarium_name", "config_path", "pwd", "name")
_LINE = 200
# For so many sessions a list of a terminal shows the place.
_PLACES = 100


def place_of(
    row: dict[str, Any], hits: Sequence[SaidHit], words: list[str]
) -> dict[str, Any] | None:
    """The part with the most of ``words``, in one line: ``{"text", "agent", "turn"}``.

    ``None`` when what a list shows of the session, a ``row`` of the index, has all of them.
    """
    if not hits:
        return None
    if not any(hit.only_there for hit in hits):
        shown = _shown(row)
        if all(word.casefold() in shown for word in words):
            return None
    counts = Counter(block for hit in hits for block in hit.ids)
    best = max(counts, key=lambda block: (counts[block], block))
    block = hits[0].table.block(best)
    at = bisect_right(block.turns, closest(block.text, words), key=lambda one: one[0])
    return {
        "text": " ".join(passage(block.text, words).split()),
        "agent": block.agent,
        "turn": block.turns[at - 1][1] if at else None,
    }


def places_with(table: SaidTable, query: str, among: Sequence[str]) -> dict[str, str]:
    """The files of ``among`` that have each word of ``query``, with the part that has most.

    After the first ones that part is "": a list shows it for so many only.
    """
    found = [table.hits(word) for word in typing_expressions(query)]
    words, parts = searched_words(query), {}
    for name in among if found else ():
        if not all(name in one for one in found):
            continue
        hits = [SaidHit(table, one[name][1], True) for one in found]
        part = place_of({}, hits, words)["text"] if len(parts) < _PLACES else ""
        parts[name] = part
    return parts


def _shown(row: dict[str, Any]) -> str:
    said = [str(row.get(key) or "")[:_LINE] for key in ("preview", "last_user")]
    called = [str(row.get(key) or "") for key in _CALLED]
    return "\n".join([*said, *called, *(row.get("agents") or [])]).casefold()


__all__ = ["place_of", "places_with"]
