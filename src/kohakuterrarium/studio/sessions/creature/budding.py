"""Make a second creature out of a running one on any machine, and take it back."""

from contextlib import nullcontext
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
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


__all__ = ["bud", "bud_before", "give_back"]
