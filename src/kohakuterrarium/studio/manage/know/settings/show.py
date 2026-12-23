"""``kt_look`` at 'settings': the list of all groups, and one of them in detail."""

import asyncio
from collections.abc import Iterable

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.studio.manage.know import guide
from kohakuterrarium.studio.manage.know.settings import around
from kohakuterrarium.studio.manage.know.settings.entry import Entry, Here
from kohakuterrarium.studio.manage.know.settings.page import (
    agents,
    ai,
    general,
    system,
)

ENTRIES: tuple[Entry, ...] = (
    *system.ENTRIES,
    *ai.ENTRIES,
    *agents.ENTRIES,
    *general.ENTRIES,
    *around.ENTRIES,
)
_HEAD = (
    "All settings with their value now. settings/NAME says more about one, and where a "
    "person sets it: page, ktui, command. The address behind each opens it in the page."
)
_SET_NOW = (
    "## In this KT now\n\nThe user sets these. Tell what of them answers the question, "
    "with its link and the name the page has for it, in the user's language. A place "
    "that has no link here is told in words."
)
# Words that fit more settings than this say nothing about which one is meant.
FEW = 4
_OTHERS = "The other settings of this KT belong to whoever runs it."


def visible(here: Here) -> list[Entry]:
    """The groups the user of ``here`` has in front of them."""
    return [entry for entry in ENTRIES if here.runs_host or not entry.host]


async def show(here: Here, name: str = "", search: str = "") -> str:
    """All groups, those that fit ``search``, or the one called ``name``."""
    if name:
        return await _one(here, name)
    entries = visible(here)
    if search:
        entries = _fitting(entries, search)
        if not entries:
            return "No setting fits. at='settings' lists all; at='guide' may know more."
    values = await asyncio.gather(*(entry.value(here) for entry in entries))
    lines = [_HEAD, ""]
    for entry, value in zip(entries, values):
        address = entry.address(here)
        lines.append(
            f"{entry.id}: {entry.about} Now: {value}"
            + (f" ({address})" if address else "")
        )
    if not here.runs_host:
        lines.append(_OTHERS)
    return "\n".join(lines)


async def set_now(here: Here, page: str, search: str = "") -> str:
    """How the things of a page of the guide, and those that fit ``search``, are set."""
    there = visible(here)
    entries = [e for e in there if page in (e.guide, *e.matters_in)]
    fitting = _fitting(there, search)
    if len(fitting) <= FEW:
        entries += [e for e in fitting if e not in entries]
    if not entries:
        return ""
    values = await asyncio.gather(*(entry.value(here) for entry in entries))
    lines = [_SET_NOW]
    for entry, value in zip(entries, values):
        address = entry.address(here)
        link = f" [{entry.id}]({address})" if address else ""
        lines.append(f"- {entry.about} Now: {value}.{link}")
    return "\n".join(lines)


async def _one(here: Here, name: str) -> str:
    entries = visible(here)
    fitting = [entry for entry in entries if entry.id == name]
    fitting = fitting or [e for e in entries if e.page == f"settings/{name}"]
    fitting = fitting or [e for e in entries if e.page.startswith(f"settings/{name}/")]
    if not fitting:
        names = ", ".join(entry.id for entry in entries)
        raise NotFoundError(f"No setting is called {name!r}; there are: {names}")
    parts = []
    for entry in fitting:
        value, more = await asyncio.gather(entry.value(here), entry.details(here))
        lines = [f"{entry.id}: {entry.about}", f"Now: {value}", *more]
        if address := entry.address(here):
            lines.append(f"Link for the user: [words]({address})")
        parts.append("\n".join(lines))
    language = guide.language_of_user(here.reach.user_id)
    for page in dict.fromkeys(entry.guide for entry in fitting):
        parts.append(await asyncio.to_thread(where, language, page))
    return "\n\n".join(parts)


def where(language: str, page: str) -> str:
    """The table of a page that says where its things are set, or the page alone."""
    table = guide.where_to_set(language, page)
    if not table:
        return f"Guide: guide/{page}"
    return f"Where a person sets it (from guide/{page}):\n{table}"


def _fitting(entries: Iterable[Entry], search: str) -> list[Entry]:
    wanted = guide.subjects(search)
    scored = []
    for entry in entries:
        said = " ".join((entry.id, entry.page, entry.about, *entry.words)).lower()
        score = sum(word in said for word in wanted if len(word) > 2)
        if score:
            scored.append((score, entry))
    best = max((score for score, _ in scored), default=0)
    return [entry for score, entry in scored if score == best]


__all__ = ["ENTRIES", "set_now", "show", "visible", "where"]
