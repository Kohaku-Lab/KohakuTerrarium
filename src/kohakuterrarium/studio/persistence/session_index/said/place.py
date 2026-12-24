"""Where in a session the words of a search were said."""

from bisect import bisect_right
from collections import Counter
from collections.abc import Sequence
from typing import Any

from kohakuterrarium.session.pearls.words import closest, passage
from kohakuterrarium.studio.persistence.session_index.said.table import SaidHit

# What a list shows of a session, and how much of a longer text.
_CALLED = ("title", "summary", "terrarium_name", "config_path", "pwd", "name")
_LINE = 200


def place_of(
    row: dict[str, Any], hits: Sequence[SaidHit], words: list[str]
) -> dict[str, Any] | None:
    """The part with the most of ``words``: ``{"text", "agent", "turn"}``.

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
        "text": passage(block.text, words),
        "agent": block.agent,
        "turn": block.turns[at - 1][1] if at else None,
    }


def _shown(row: dict[str, Any]) -> str:
    said = [str(row.get(key) or "")[:_LINE] for key in ("preview", "last_user")]
    called = [str(row.get(key) or "") for key in _CALLED]
    return "\n".join([*said, *called, *(row.get("agents") or [])]).casefold()


__all__ = ["place_of"]
