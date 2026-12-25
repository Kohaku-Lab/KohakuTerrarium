"""Where the creatures of a node may work at a screen, and the desks it keeps."""

import asyncio
from collections.abc import Awaitable
from dataclasses import asdict
from typing import Any

from kohakuterrarium.computer.desks import (
    clear_place,
    kept_desks,
    remove_desk,
    used_places,
)
from kohakuterrarium.computer.errors import ComputerError
from kohakuterrarium.computer.places.known import known_places
from kohakuterrarium.computer.places.protocol import (
    NOT_HERE,
    READY,
    Controlled,
    DeskInfo,
    Licensed,
    Place,
    PlaceState,
)
from kohakuterrarium.computer.settings import load_settings, save_settings
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.studio.node.sessions.deleting import files_of
from kohakuterrarium.studio.persistence.session_index.reconcile import (
    read_entry_from_disk,
)
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Work that goes on after its call; the state of the place tells how it goes.
_going_on: set[asyncio.Task] = set()


@node_op("computer.settings")
async def read(service: Any) -> dict[str, Any]:
    """The user's choices, and every place with whether it can be used here."""
    settings = await asyncio.to_thread(load_settings)
    places = known_places()
    states = await asyncio.gather(*(place.state() for place in places.values()))
    controls = {
        place.id: {"controls": await place.controls()}
        for place, state in zip(places.values(), states)
        if isinstance(place, Controlled) and state.status != NOT_HERE
    }
    return {
        **asdict(settings),
        "places": list(settings.places),
        "known": [
            {
                "id": place.id,
                "chosen": place.id in settings.places,
                "walled": place.features.walled,
                "installs": place.features.installs,
                "keeps": place.features.keeps,
                "shared": place.features.shared,
                "deaf": place.features.deaf,
                "licensed": isinstance(place, Licensed),
                **_shown(state),
                **controls.get(place.id, {}),
                "usable": state.usable or state.status == READY,
            }
            for place, state in zip(places.values(), states)
        ],
    }


@node_op("computer.save")
async def save(service: Any, *, values: dict[str, Any]) -> dict[str, Any]:
    """Store some of the choices; running creatures follow at their next answer."""
    await asyncio.to_thread(save_settings, values)
    return await read(service)


@node_op("computer.licences")
async def licences(service: Any, *, place: str) -> list[dict[str, Any]]:
    """The terms the user has to accept before ``place`` can be set up."""
    found = _known(place)
    if not isinstance(found, Licensed):
        return []
    return [asdict(licence) for licence in await found.open_licences()]


@node_op("computer.set_up")
async def set_up(
    service: Any, *, place: str, accepted: list[str] | None = None
) -> dict[str, Any]:
    """Begin to make ``place`` ready and return at once.

    ``accepted`` are the fingerprints of the licences the user accepted just now.
    """
    found = _known(place)
    if accepted and isinstance(found, Licensed):
        await found.accept(accepted)
    _go_on(found.set_up(lambda stage: None))
    # one turn, so that the answer already says that it is being set up
    await asyncio.sleep(0.05)
    return await read(service)


@node_op("computer.control")
async def control(service: Any, *, place: str, name: str, value: Any) -> dict[str, Any]:
    """Use a control that only this place has, such as the sound of the second seat."""
    found = _known(place)
    if not isinstance(found, Controlled):
        raise InvalidRequestError(f"{place} has no controls of its own")
    await found.control(name, value)
    return await read(service)


@node_op("computer.clear")
async def clear(service: Any, *, place: str) -> dict[str, Any]:
    """Delete everything of ``place``: its desks and what was set up for it."""
    await clear_place(_known(place))
    return await read(service)


@node_op("computer.desks")
async def desks(service: Any) -> list[dict[str, Any]]:
    """The desks that are kept, with their sizes; this may take some seconds.

    ``about`` is a message of the session as the list of sessions shows it, empty for
    one that is not saved here.
    """
    found = await kept_desks(used_places())
    about = await asyncio.to_thread(_previews, service.engine, found)
    return [asdict(desk) | {"about": about[desk.session]} for desk in found]


@node_op("computer.delete_desk")
async def delete_desk(service: Any, *, place: str, desk: str) -> None:
    """Delete a desk with everything in it."""
    await remove_desk(_known(place), desk)


def _previews(engine: Any, found: list[DeskInfo]) -> dict[str, str]:
    about = {}
    for session in {desk.session for desk in found}:
        entries = map(read_entry_from_disk, sorted(files_of(engine, [session])))
        about[session] = next((one.preview for one in entries if one), "")
    return about


def _shown(state: PlaceState) -> dict[str, Any]:
    """A state without what is only for creatures."""
    return {k: v for k, v in asdict(state).items() if k != "told_creature"}


def _known(place: str) -> Place:
    found = known_places().get(place)
    if found is None:
        raise NotFoundError(f"there is no place {place!r}")
    return found


def is_setting_up() -> bool:
    """Whether a place is being set up now."""
    return bool(_going_on)


def _go_on(work: Awaitable[None]) -> None:
    async def run() -> None:
        try:
            await work
        except ComputerError as exc:
            logger.warning("A place could not be set up", error=str(exc))

    task = asyncio.create_task(run())
    _going_on.add(task)
    task.add_done_callback(_going_on.discard)


__all__ = [
    "clear",
    "control",
    "delete_desk",
    "desks",
    "is_setting_up",
    "licences",
    "read",
    "save",
    "set_up",
]
