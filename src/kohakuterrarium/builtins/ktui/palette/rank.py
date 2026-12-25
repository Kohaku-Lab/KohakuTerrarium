"""What the typed words find, best first."""

import re
from collections.abc import Iterable

from kohakuterrarium.builtins.ktui.palette.entry import COMMAND, Entry

SLASH = "/"
MARKS = "/#"
_PARTS = re.compile(r"[^\W_]+")


def found(entries: Iterable[Entry], query: str) -> list[Entry]:
    """The entries ``query`` finds: every word has to be in one. A name beats what is said
    about it; equals keep the order they came in. A leading ``/`` lists commands only; a word
    after the command is its own, so then only that command is left. Without a word all
    are there but those ``apart``."""
    query = query.lstrip().casefold()
    if query.startswith(SLASH):
        entries = [e for e in entries if e.kind == COMMAND]
        name, space, _ = query.partition(" ")
        if space:
            return [e for e in entries if e.name.casefold() == name]
        query = query[1:]
    words = query.split()
    query = query.rstrip()
    if not words:
        return [e for e in entries if not e.apart]
    ranked = [(_rank(e, query, words), e) for e in entries]
    kept = [(rank, e) for rank, e in ranked if rank is not None]
    return [e for _, e in sorted(kept, key=lambda pair: pair[0])]


def _rank(entry: Entry, query: str, words: list[str]) -> int | None:
    name = entry.name.casefold()
    # a mark in front of the name counts only when it is typed
    if name[0] in MARKS and query[0] != name[0]:
        name = name[1:]
    if name == query:
        return 0
    if name.startswith(query):
        return 1
    if all(word in name for word in words):
        parts = _PARTS.findall(name)
        starts = all(any(p.startswith(w) for p in parts) for w in words)
        return 2 if starts else 3
    text = f"{name} {entry.about} {entry.said_kind} {entry.words}".casefold()
    return 4 if all(word in text for word in words) else None
