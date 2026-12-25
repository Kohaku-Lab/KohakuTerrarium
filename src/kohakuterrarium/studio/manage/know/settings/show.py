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
    "person sets it: page, ktui, command. The address behind each opens it in the page. "
    "[kt_set] marks what you change yourself when the user asks for it."
)
_SET_NOW = (
    "## In this KT now\n\nWhen they ask what is set or where: tell what of these answers "
    "it, with its link and the name the page has for it, in the user's language. A place that has no link here is "
    "told in words. The user sets them; [kt_set] marks what you change yourself when "
    "the user asks for it."
)
# Words that fit more settings than this say nothing about which one is meant.
FEW = 4
_WRITES = " [kt_set]"
NOT_YOURS = (
    "Only whoever runs this KT changes it, and the page asks for the admin token where "
    "there is one."
)
_OTHERS = "The other settings of this KT belong to whoever runs it."


def visible(here: Here) -> list[Entry]:
    """The groups the user of ``here`` has in front of them."""
    return [entry for entry in ENTRIES if here.runs_host or not entry.host]


async def show(
    here: Here, name: str = "", search: str = "", *, table: bool = True
) -> str:
    """All groups, those that fit ``search``, or the one called ``name``.

    With ``table`` the last one ends with every way to it: page, ktui and command.
    """
    if name:
        return await _one(here, name, table)
    entries = visible(here)
    if search:
        entries = (
            _fitting(entries, search)
            or await _holding(here, entries, search)
            or await asyncio.to_thread(_told_in_guide, here, entries, search)
        )
        if not entries:
            return "No setting fits. at='settings' lists all; at='guide' may know more."
    values = await asyncio.gather(*(entry.value(here) for entry in entries))
    lines = [_HEAD, ""]
    for entry, value in zip(entries, values):
        address = entry.address(here)
        lines.append(
            f"{entry.id}: {entry.about} Now: {value}"
            + (f" ({address})" if address else "")
            + (_WRITES if entry.may_write(here) else "")
        )
    if not here.runs_host:
        lines.append(_OTHERS)
    return "\n".join(lines)


async def set_now(here: Here, page: str, search: str = "") -> str:
    """How the things of a page of the guide, and those that fit ``search``, are set."""
    there = visible(here)
    entries = [e for e in there if page in (e.guide, *e.matters_in)]
    entries += [e for e in few_fitting(here, search) if e not in entries]
    if not entries:
        return ""
    values = await asyncio.gather(*(entry.value(here) for entry in entries))
    lines = [_SET_NOW]
    for entry, value in zip(entries, values):
        address = entry.address(here)
        link = f" [{entry.id}]({address})" if address else ""
        may = f"{_WRITES} setting={entry.id}" if entry.may_write(here) else ""
        lines.append(f"- {entry.about} Now: {value}.{link}{may}")
    return "\n".join(lines)


def few_fitting(here: Here, search: str) -> list[Entry]:
    """The groups that fit ``search`` best; none when they are many."""
    fitting = _fitting(visible(here), search)
    return fitting if len(fitting) <= FEW else []


def find(here: Here, name: str) -> list[Entry]:
    """The group called ``name``, or those of the section of this name."""
    entries = visible(here)
    fitting = [entry for entry in entries if entry.id == name]
    fitting = fitting or [e for e in entries if e.page == f"settings/{name}"]
    fitting = fitting or [e for e in entries if e.page.startswith(f"settings/{name}/")]
    if not fitting:
        names = ", ".join(entry.id for entry in entries)
        raise NotFoundError(f"No setting is called {name!r}; there are: {names}")
    return fitting


async def _one(here: Here, name: str, table: bool) -> str:
    group, _, part = name.partition("/")
    for entry in visible(here):
        if part and entry.id == group and entry.part is not None:
            return "\n".join(await asyncio.to_thread(entry.part, here, part))
    fitting = find(here, name)
    parts = []
    for entry in fitting:
        value, more = await asyncio.gather(entry.value(here), entry.details(here))
        lines = [f"{entry.id}: {entry.about}", f"Now: {value}", *more]
        if address := entry.address(here):
            lines.append(f"Link for the user: [words]({address})")
        lines += await asyncio.to_thread(_to_write, here, entry)
        parts.append("\n".join(lines))
    language = guide.language_of_user(here.reach.user_id)
    for page in dict.fromkeys(entry.guide for entry in fitting):
        if table:
            parts.append(await asyncio.to_thread(where, language, page))
        else:
            parts.append(f"In ktui and by command: guide/{page}")
    return "\n\n".join(parts)


def _to_write(here: Here, entry: Entry) -> list[str]:
    """How a manager changes the group, or that the user does it."""
    if entry.write is None:
        return [entry.by_user]
    if not entry.may_write(here):
        return [NOT_YOURS]
    takes = entry.write.takes(here).items()
    return [
        f"When the user asks for it: kt_set(setting={entry.id!r}, values={{...}}) with",
        *(f"- {name}: {what}" for name, what in takes),
        entry.write.holds,
    ]


def where(language: str, page: str, page_only: bool = False) -> str:
    """The table of a page that says where its things are set, or the page alone."""
    table = guide.where_to_set(language, page, page_only=page_only)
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


def _told_in_guide(here: Here, entries: list[Entry], search: str) -> list[Entry]:
    """The groups of the guide that fits best, which knows the language of the user."""
    language = guide.language_of_user(here.reach.user_id)
    _, page = guide.search(language, search)
    return [entry for entry in entries if entry.guide == page]


async def _holding(here: Here, entries: list[Entry], search: str) -> list[Entry]:
    """The groups with a word of ``search`` in what they hold, such as a provider."""
    wanted = [word for word in guide.subjects(search) if len(word) > 2]
    values = await asyncio.gather(*(entry.value(here) for entry in entries))
    details = await asyncio.gather(*(entry.details(here) for entry in entries))
    fitting = []
    for entry, value, more in zip(entries, values, details):
        held = "\n".join((value, *more)).lower()
        if any(word in held for word in wanted):
            fitting.append(entry)
    return fitting


__all__ = [
    "ENTRIES",
    "NOT_YOURS",
    "few_fitting",
    "find",
    "set_now",
    "show",
    "visible",
    "where",
]
