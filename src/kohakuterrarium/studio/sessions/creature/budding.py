"""Make a second creature out of a running one on any machine, and take it back."""

from contextlib import nullcontext
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio._runtime import local_service
from kohakuterrarium.studio.node.sessions.here import ask_here, is_creature_here
from kohakuterrarium.studio.sessions.lifecycle import once_back
from kohakuterrarium.studio.sessions.naming import names_elsewhere
from kohakuterrarium.studio.sessions.undone_start import cut_off_told
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.service.service import TerrariumService


async def bud_before(service: TerrariumService, creature_id: str) -> dict[str, Any]:
    """What one should know before a creature becomes two: ``cannot``, the free
    ``name``, its ``folder`` and why the bud has to work in the ``same_folder``.

    ``cannot`` is ``older`` when the KohakuTerrarium of its machine does not know how.
    """
    taken = names_elsewhere(service, creature_id)
    try:
        return await _ask(service, "sessions.bud_before", creature_id, taken=taken)
    except NodeOperationError:
        return {"cannot": "older"}


async def bud(service: TerrariumService, creature_id: str, **asked: Any) -> dict:
    """Make a bud; ``asked`` are fields of ``terrarium.budding.asked.BudAsked``.

    Returns its ``creature_id``, ``session_id``, ``name``, ``folder`` and the ``branch``
    it works on, which is empty in the same folder.
    """
    home = getattr(service, "home_of", None)
    machine = home(creature_id) if home is not None else None
    told = (
        cut_off_told(service, machine, joins=True, asked=False)
        if machine
        else nullcontext()
    )
    asked["taken"] = names_elsewhere(service, creature_id)
    async with once_back(service, creature_id):
        with told:
            made = await _changed(service, "sessions.bud", creature_id, **asked)
    return made


async def give_back(service: TerrariumService, creature_id: str) -> dict[str, str]:
    """Have a bud hand what it learned to its original, which is returned."""
    async with once_back(service, creature_id):
        return await _changed(service, "sessions.give_back", creature_id)


async def going_with(
    service: TerrariumService, creature_id: str, *, subtree: bool
) -> list[str]:
    """The ids of the creatures that are removed with this one, its own first."""
    going = [creature_id]
    if subtree:
        known = await service.list_creatures()
        for one in going:
            going += [
                other.creature_id
                for other in known
                if other.parent_creature_id == one and other.creature_id not in going
            ]
    return going


async def copies_left(
    service: TerrariumService, creature_ids: list[str]
) -> list[dict[str, str]]:
    """``name``, ``folder`` and ``branch`` of the copies of projects that stay of these
    creatures, which were removed; only those that are known by now."""
    asked = {"creature_ids": creature_ids}
    if local_service(service) is service:
        return await ask_here(service, "sessions.copies_left", **asked)
    # A machine with an older KohakuTerrarium does not answer.
    told = await service.node_call_each("sessions.copies_left", asked)
    return [row for rows in told.values() for row in rows]


async def _changed(
    service: TerrariumService, operation: str, creature_id: str, /, **args: Any
) -> dict[str, Any]:
    try:
        done = await _ask(service, operation, creature_id, **args)
    except NodeOperationError as exc:
        raise InvalidRequestError(
            "The KohakuTerrarium of that machine is older and does not know buds. "
            "Update it there."
        ) from exc
    # What this computer knows of the creatures of a worker.
    home = getattr(service, "home_of", lambda _id: None)(creature_id)
    await service.list_creatures(**({"nodes": {home}} if home else {}))
    return done


async def _ask(
    service: TerrariumService, operation: str, creature_id: str, /, **args: Any
) -> Any:
    asked = {"creature_id": creature_id, **args}
    if is_creature_here(service, creature_id):
        return await ask_here(service, operation, **asked)
    return await service.node_call(operation, asked, creature=creature_id)


__all__ = ["bud", "bud_before", "copies_left", "give_back", "going_with"]
