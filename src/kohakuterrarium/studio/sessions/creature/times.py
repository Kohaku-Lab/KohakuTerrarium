"""The timed checks a user gives a creature: set, changed and taken away, wherever it runs."""

from typing import Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.modules.trigger.when import is_happening, read_wake
from kohakuterrarium.studio.node import operations
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.service.service import TerrariumService

operations.load()


async def set_check(
    service: TerrariumService,
    creature_id: str,
    when: dict[str, Any],
    prompt: str,
    name: str = "",
) -> dict[str, Any]:
    """Tell the creature ``prompt`` by the schedule or happening ``when``, in place of the
    one called ``name``; its ``{id, when, at, prompt}``."""
    if not prompt.strip():
        raise InvalidRequestError("Say what the creature is told then")
    args = {"when": read_wake(when), "prompt": prompt.strip(), "name": name}
    setting = "set_happening" if is_happening(when) else "set_time"
    return await _asked(service, f"creatures.{setting}", creature_id, args)


async def drop_check(
    service: TerrariumService, creature_id: str, name: str
) -> dict[str, Any]:
    """Take the time called ``name`` from the creature; the row it had."""
    return await _asked(service, "creatures.drop_time", creature_id, {"name": name})


async def _asked(
    service: TerrariumService, operation: str, creature_id: str, args: dict[str, Any]
) -> dict[str, Any]:
    args = {"creature_id": creature_id, **args}
    try:
        return await service.node_call(operation, args, creature=creature_id)
    except NotFoundError:
        raise
    except KeyError as exc:
        raise NotFoundError(f"creature {creature_id!r} not found") from exc
    except NodeOperationError as exc:
        raise InvalidRequestError(
            "The KT on the machine of this creature cannot set this yet; it has to be "
            "updated first"
        ) from exc


__all__ = ["drop_check", "set_check"]
