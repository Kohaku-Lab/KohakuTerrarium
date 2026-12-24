"""The desks that are kept, in every place that was ever used here, and whose they are."""

import asyncio
import json
from collections.abc import Collection, Iterable
from dataclasses import replace
from pathlib import Path

from kohakuterrarium.computer.errors import ComputerError
from kohakuterrarium.computer.linux.names import desk_name
from kohakuterrarium.computer.places.known import known_places
from kohakuterrarium.computer.places.protocol import Desk, DeskInfo, Place
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.file.atomic import read_json, write_json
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


def _owner_path(name: str) -> Path:
    return config_path() / "computer" / "owners" / f"{name}.json"


def has_owner(desk: Desk) -> bool:
    """Whether some creature works at this desk or left something on it."""
    return _owner_path(desk_name(desk)).exists()


def note_owner(desk: Desk) -> None:
    """Remember whose desk it is now; what a place wrote on it stays as it began."""
    path = _owner_path(desk_name(desk))
    owner = {"session": desk.session, "creature": desk.creature}
    if read_json(path) != owner:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_json(path, owner)


def _with_owner(info: DeskInfo) -> DeskInfo:
    # every place ends the id of a desk with its name
    owner = read_json(_owner_path(info.id.rpartition("-")[2]))
    return replace(info, **owner) if owner else info


async def remove_desk(place: Place, desk_id: str) -> None:
    """Delete a desk and what is remembered of it."""
    await place.remove(desk_id)
    _owner_path(desk_id.rpartition("-")[2]).unlink(missing_ok=True)


async def clear_place(place: Place) -> None:
    """Delete all desks of ``place``, what was set up for it, and what is remembered."""
    names = [desk.id for desk in await kept_desks([place], sizes=False)]
    await place.clear()
    for name in names:
        _owner_path(name.rpartition("-")[2]).unlink(missing_ok=True)


async def kept_desks(places: Iterable[Place], sizes: bool = True) -> list[DeskInfo]:
    """The desks of every one of ``places`` that can be asked now."""

    async def ask(place: Place) -> list[DeskInfo]:
        try:
            return await place.desks(sizes=sizes)
        except ComputerError as exc:
            logger.info("A place does not tell its desks", place=place.id, error=exc)
            return []

    told = await asyncio.gather(*map(ask, places))
    return [_with_owner(desk) for some in told for desk in some]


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
            await remove_desk(places[desk.place], desk.id)
        except ComputerError as exc:
            left += 1
            logger.warning("A desktop was not deleted", desk=desk.id, error=str(exc))
    return left
