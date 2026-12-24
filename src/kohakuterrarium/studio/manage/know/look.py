"""What a manager reads to help its user know KT: guide, settings, usage and log."""

import asyncio
from typing import Any

from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.know import guide
from kohakuterrarium.studio.manage.know.log import log
from kohakuterrarium.studio.manage.know.settings.entry import Entry, Here
from kohakuterrarium.studio.manage.know.settings.page.system import machines
from kohakuterrarium.studio.manage.know.settings.show import (
    few_fitting,
    find,
    set_now,
    show,
    visible,
    where,
)
from kohakuterrarium.studio.manage.know.usage import usage
from kohakuterrarium.studio.manage.point.point import (
    has_page,
    page_language,
    ways_to_show,
)

PLACES = ("guide", "settings", "machines", "usage", "log")


def place_of(at: str) -> tuple[str, str] | None:
    """``guide/cost`` as its two parts; ``None`` when ``at`` is something else."""
    place, _, name = at.partition("/")
    return (place, name.strip("/")) if place in PLACES else None


async def know(
    service: Any, reach: Reach, place: str, name: str, search: str, last: int = 0
) -> str:
    """One of :data:`PLACES`, or what of it fits ``search``; of the log ``last`` lines."""
    here = Here(service, reach)
    if place == "log":
        return await asyncio.to_thread(log, here, search, last)
    if place == "machines":
        return "\n".join(await machines(here))
    if place == "settings":
        text = await show(here, name, search, table=not has_page(service))
        entries = find(here, name.partition("/")[0]) if name else []
        return await _with_controls(here, entries, text)
    language = page_language(service)
    if language not in guide.WHERE:
        language = await asyncio.to_thread(guide.language_of_user, reach.user_id)
    if place == "usage":
        text = await usage(reach, name)
        table = await asyncio.to_thread(where, language, "cost", has_page(service))
        return f"{text}\n\n{table}\n\n({guide.link_to('cost')} opens this page for the user.)"
    if not search and not name:
        return await asyncio.to_thread(guide.contents, language)
    if search:
        text, page = await asyncio.to_thread(
            guide.search, language, search, page_only=has_page(service)
        )
        if page:
            table = await asyncio.to_thread(where, language, page, has_page(service))
            text += f"\n\n{table}"
    else:
        text = await asyncio.to_thread(guide.read, language, name)
        page = name.partition("#")[0]
        if page not in guide.PARTS:
            page = (await asyncio.to_thread(guide.find, language, page)).name
            text += f"\n\n({guide.link_to(page)} opens this page for the user.)"
    now = await set_now(here, page, search)
    entries = [e for e in visible(here) if e.guide == page]
    if search:
        entries = few_fitting(here, search)
    return await _with_controls(here, entries, f"{text}\n\n{now}" if now else text)


async def _with_controls(here: Here, entries: list[Entry], text: str) -> str:
    """After ``text``, the controls of ``entries`` when the user has the page open."""
    if not entries or not has_page(here.service):
        return text
    ways = await ways_to_show(here, entries)
    return f"{text}\n\n{ways}" if ways else text


__all__ = ["PLACES", "know", "place_of"]
