"""The desks that are kept, in every place that was ever used here."""

import asyncio
import json
from collections.abc import Collection, Iterable
from pathlib import Path

from kohakuterrarium.computer.errors import ComputerError
from kohakuterrarium.computer.places.known import known_places
from kohakuterrarium.computer.places.protocol import DeskInfo, Place
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _used_path() -> Path:
    return config_path() / "computer" / "used.json"


def used_places() -> list[Place]:
    """The places where a desk was opened once; asking others costs time for nothing."""
    try:
        used = json.loads(_used_path().read_text("utf-8"))
    except (OSError, ValueError):
        return []
    return [place for name, place in known_places().items() if name in used]


def note_used(place_id: str) -> None:
    """Remember that ``place_id`` may keep desks from now on."""
    path = _used_path()
    try:
        used = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        used = []
    if place_id in used:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps([*used, place_id]), encoding="utf-8")
    draft.replace(path)


async def kept_desks(places: Iterable[Place], sizes: bool = True) -> list[DeskInfo]:
    """The desks of every one of ``places`` that can be asked now."""

    async def ask(place: Place) -> list[DeskInfo]:
        try:
            return await place.desks(sizes=sizes)
        except ComputerError as exc:
            logger.info("A place does not tell its desks", place=place.id, error=exc)
            return []

    return [desk for some in await asyncio.gather(*map(ask, places)) for desk in some]


async def desks_of(sessions: Collection[str]) -> list[DeskInfo]:
    """The desks that belong to one of these saved sessions."""
    found = await kept_desks(used_places(), sizes=False)
    return [desk for desk in found if desk.session in sessions]


async def delete_desks_of(sessions: Collection[str]) -> int:
    """Delete the desks of these sessions; returns how many could not be deleted."""
    places = known_places()
    left = 0
    for desk in await desks_of(sessions):
        try:
            await places[desk.place].remove(desk.id)
        except ComputerError as exc:
            left += 1
            logger.warning("A desktop was not deleted", desk=desk.id, error=str(exc))
    return left
