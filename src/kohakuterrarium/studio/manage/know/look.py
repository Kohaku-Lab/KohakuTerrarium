"""What a manager reads to help its user know KT: the guide and the settings."""

import asyncio
from typing import Any

from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.know import guide
from kohakuterrarium.studio.manage.know.settings.entry import Here
from kohakuterrarium.studio.manage.know.settings.page.system import machines
from kohakuterrarium.studio.manage.know.settings.show import show

PLACES = ("guide", "settings", "machines")


def place_of(at: str) -> tuple[str, str] | None:
    """``guide/cost`` as its two parts; ``None`` when ``at`` is something else."""
    place, _, name = at.partition("/")
    return (place, name.strip("/")) if place in PLACES else None


async def know(service: Any, reach: Reach, place: str, name: str, search: str) -> str:
    """The guide, the settings or the machines, or what fits ``search`` in them."""
    here = Here(service, reach)
    if place == "machines":
        return "\n".join(machines(here))
    if place == "settings":
        return await show(here, name, search)
    language = await asyncio.to_thread(guide.language_of_user, reach.user_id)
    if search:
        return await asyncio.to_thread(guide.search, language, search)
    if name:
        return await asyncio.to_thread(guide.read, language, name)
    return await asyncio.to_thread(guide.contents, language)


__all__ = ["PLACES", "know", "place_of"]
