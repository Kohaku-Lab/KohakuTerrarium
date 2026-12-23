"""What a manager reads to help its user know KT: guide, settings and usage."""

import asyncio
from typing import Any

from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.know import guide
from kohakuterrarium.studio.manage.know.settings.entry import Here
from kohakuterrarium.studio.manage.know.settings.page.system import machines
from kohakuterrarium.studio.manage.know.settings.show import set_now, show, where
from kohakuterrarium.studio.manage.know.usage import usage
from kohakuterrarium.studio.manage.point.pages import pages_of

PLACES = ("guide", "settings", "machines", "usage")
_CAN_SHOW = (
    "The user has KT open now, so you can show it there. Did they ask how to do "
    "something? Then your next call is kt_look(at='page'), and kt_point after it frames "
    "each step for them. A question what something is or why is answered in words."
)


def place_of(at: str) -> tuple[str, str] | None:
    """``guide/cost`` as its two parts; ``None`` when ``at`` is something else."""
    place, _, name = at.partition("/")
    return (place, name.strip("/")) if place in PLACES else None


async def know(service: Any, reach: Reach, place: str, name: str, search: str) -> str:
    """The guide, the settings, the machines or the usage, or what fits ``search``."""
    text = await _read(service, reach, place, name, search)
    if name and place in ("guide", "settings") and _has_page(service):
        return f"{_CAN_SHOW}\n\n{text}"
    return text


def _has_page(service: Any) -> bool:
    return service is not None and pages_of(as_engine(service)).front() is not None


async def _read(service: Any, reach: Reach, place: str, name: str, search: str) -> str:
    here = Here(service, reach)
    if place == "machines":
        return "\n".join(machines(here))
    if place == "settings":
        return await show(here, name, search)
    language = await asyncio.to_thread(guide.language_of_user, reach.user_id)
    if place == "usage":
        text = await usage(reach, name)
        table = await asyncio.to_thread(where, language, "cost")
        return f"{text}\n\n{table}\n\n({guide.link_to('cost')} opens this page for the user.)"
    if not search and not name:
        return await asyncio.to_thread(guide.contents, language)
    if search:
        text, page = await asyncio.to_thread(guide.search, language, search)
        if page:
            text += "\n\n" + await asyncio.to_thread(where, language, page)
    else:
        text = await asyncio.to_thread(guide.read, language, name)
        page = name.partition("#")[0]
        if page not in guide.PARTS:
            page = (await asyncio.to_thread(guide.find, language, page)).name
            text += f"\n\n({guide.link_to(page)} opens this page for the user.)"
    return "\n\n".join(
        part for part in (text, await set_now(here, page, search)) if part
    )


__all__ = ["PLACES", "know", "place_of"]
