"""The pearls that a search finds, one row for all copies of each (blocking)."""

import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.session.pearls.words import passage
from kohakuterrarium.studio.persistence.projects import (
    UNASSIGNED,
    annotate_rows,
    session_scope,
)
from kohakuterrarium.studio.persistence.session_index.joined import JoinedIndex
from kohakuterrarium.studio.persistence.session_index.pearls.collect import (
    Shelf,
    collect_pearls,
)
from kohakuterrarium.studio.persistence.session_index.pearls.texts import PearlTexts
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem

MAX_LIST_LIMIT = 1000
_SESSION_FIELDS = (
    "name",
    "title",
    "summary",
    "preview",
    "agents",
    "config_path",
    "terrarium_name",
    "node_id",
    "pwd",
    "project",
    "status",
    "last_active",
    "given",
)


@dataclass(frozen=True)
class _Found:
    """The rows found, and how many others were not searched to their end."""

    pearls: list[dict[str, Any]]
    cut: int


def search_pearls(
    joined: JoinedIndex,
    *,
    seconds: float,
    limit: int,
    offset: int,
    user_id: int | None,
    **asked: Any,
) -> dict[str, Any]:
    """One page of what :func:`_find` answers to ``asked``, with the sessions named in it.

    Files are read for about ``seconds``; ``unread`` counts the sessions left over.
    """
    until = time.monotonic() + seconds
    shelf = collect_pearls(joined, seconds=seconds)
    view, _ = session_scope(joined, None, user_id=user_id)
    annotate_rows(view, shelf.sessions.values())
    texts = PearlTexts(shelf, until=until)
    found = _find(shelf, texts, **asked)
    limit, offset = max(1, min(limit, MAX_LIST_LIMIT)), max(0, offset)
    page = _with_passages(found.pearls[offset : offset + limit], texts)
    texts.keep()
    shown = {pearl["session"] for pearl in page}
    return {
        "pearls": page,
        "sessions": {
            name: _shown(row) for name, row in shelf.sessions.items() if name in shown
        },
        "projects": _projects(shelf),
        "total": len(found.pearls),
        "cut": found.cut,
        "unread": shelf.unread + len(texts.unread),
    }


def _shown(row: dict[str, Any]) -> dict[str, Any]:
    return {field: row.get(field) for field in _SESSION_FIELDS}


def session_row(index: SessionIndex, path: Path) -> dict[str, Any]:
    """The session at ``path`` as :func:`search_pearls` names it."""
    row = index.get(path.name) or {}
    return {**_shown(row), "name": normalize_session_stem(path)}


def _find(
    shelf: Shelf,
    texts: PearlTexts,
    *,
    search: str,
    title_only: bool,
    kind: str | None,
    project: str | None,
) -> _Found:
    """One row for each pearl that holds every word searched, for all its copies.

    ``in_sessions`` names the sessions with an unchanged copy; the row is that of the
    newest one that fits. ``in_text`` has the words that only the pearl's text holds.
    Those with the words in the title come first, then around it, then in the text,
    and a word before a part of one; else the newest first.
    """
    words = search.casefold().split()
    copies: dict[str, dict[str, None]] = {}
    for pearl in shelf.pearls:
        copies.setdefault(pearl["same_as"], {})[pearl["session"]] = None
    found: dict[str, dict[str, Any]] = {}
    read: dict[str, tuple[str, bool]] = {}
    cut: set[str] = set()
    for pearl in shelf.pearls:
        row = shelf.sessions[pearl["session"]]
        if kind not in (None, pearl["kind"]) or project not in (None, _project_id(row)):
            continue
        same = pearl["same_as"]
        if same in found:
            continue
        said = _title_of(pearl) if title_only else _said_of(pearl, row)
        in_text = [word for word in words if word not in said]
        if in_text:
            if title_only:
                continue
            if same not in read:
                if (text := texts.of(pearl)) is None:
                    continue
                read[same] = text[0].casefold(), text[1]
            text, is_cut = read[same]
            if not all(word in text for word in in_text):
                cut |= {same} if is_cut else set()
                continue
        found[same] = {**pearl, "in_sessions": list(copies[same]), "in_text": in_text}
    rows = list(found.values())
    if words:
        whole = [re.compile(rf"(?<![a-z0-9]){re.escape(word)}") for word in words]
        rows.sort(key=lambda row: _rank(row, whole, shelf, read))
    return _Found(rows, len(cut - found.keys()))


def _rank(
    pearl: dict[str, Any],
    words: list[re.Pattern[str]],
    shelf: Shelf,
    read: dict[str, tuple[str, bool]],
) -> int:
    """How far from its title the last of ``words`` first begins one; 3 for a part of one."""
    title = _title_of(pearl)
    said = _said_of(pearl, shelf.sessions[pearl["session"]])
    text, _ = read.get(pearl["same_as"], ("", False))
    places = (title, said, text)
    return max(
        next((i for i, place in enumerate(places) if word.search(place)), len(places))
        for word in words
    )


def _with_passages(
    pearls: list[dict[str, Any]], texts: PearlTexts
) -> list[dict[str, Any]]:
    """``pearls`` with the part of the text that has the words found only there."""
    return [
        (
            {**pearl, "excerpt": passage(text[0], pearl["in_text"])}
            if pearl["in_text"] and (text := texts.of(pearl))
            else pearl
        )
        for pearl in pearls
    ]


def _title_of(pearl: dict[str, Any]) -> str:
    return str(pearl["title"] or "").casefold()


def _said_of(pearl: dict[str, Any], row: dict[str, Any]) -> str:
    """The words around ``pearl``: its own, its session's and its project's."""
    parts = (
        pearl["title"],
        pearl["creature"],
        pearl["session"],
        row.get("title"),
        row.get("summary"),
        row.get("preview"),
        row.get("terrarium_name"),
        (row.get("project") or {}).get("name"),
        (row.get("project") or {}).get("above"),
    )
    return "\n".join(str(part or "") for part in parts).casefold()


def _project_id(row: dict[str, Any]) -> str:
    return (row.get("project") or {}).get("id") or UNASSIGNED


def _projects(shelf: Shelf) -> list[dict[str, str]]:
    """The projects with pearls by name; those of no project count as the last one."""
    none = {"id": UNASSIGNED, "name": "", "above": ""}
    known = {
        project["id"]: project
        for row in shelf.sessions.values()
        for project in [row.get("project") or none]
    }

    def order(project: dict[str, str]) -> tuple[bool, str, str]:
        name = project["name"].casefold()
        return project["id"] == UNASSIGNED, name, project.get("above") or ""

    return sorted(known.values(), key=order)


__all__ = ["MAX_LIST_LIMIT", "session_row", "search_pearls"]
