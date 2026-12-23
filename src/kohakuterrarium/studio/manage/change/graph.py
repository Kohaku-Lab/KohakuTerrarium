"""Changes of the graph of a session: creatures, channels and wires."""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.catalog import find_startable
from kohakuterrarium.studio.manage.change.arguments import text_of
from kohakuterrarium.studio.manage.targets import Target
from kohakuterrarium.studio.node.find import find_addressed
from kohakuterrarium.studio.node.sessions import wiring
from kohakuterrarium.studio.sessions import lifecycle, topology
from kohakuterrarium.studio.sessions.registry import session_pwd
from kohakuterrarium.terrarium.config import CreatureConfig
from kohakuterrarium.terrarium.tools.across import later_text


async def add_creature(
    service: Any, reach: Reach, target: Target, args: dict[str, Any]
) -> str:
    kind = await asyncio.to_thread(find_startable, text_of(args, "with"), reach)
    if kind.is_team:
        raise InvalidRequestError(f"{kind.name} is a team; kt_start starts it")
    name = text_of(args, "name", required=False) or kind.name
    folder = session_pwd(service, target.session_id)
    config = CreatureConfig(
        name=name,
        config_data={"name": name, "base_config": kind.ref},
        base_dir=Path(folder) if folder else Path.cwd(),
        listen_channels=_names(args, "listen"),
        send_channels=_names(args, "send"),
    )
    await lifecycle.add_creature(service, target.session_id, config)
    return f"{name} has joined {target.name}. Write to it to give it work."


async def remove_creature(
    service: Any, reach: Reach, target: Target, args: dict[str, Any]
) -> str:
    creature = target.creature
    everyone = bool(args.get("with_its_team"))
    waiting = await lifecycle.remove_creature(
        service, target.session_id, creature.creature_id, subtree=everyone
    )
    said = f"{creature.name} has left {target.name}."
    return f"{said} {later}" if (later := later_text(waiting or ())) else said


async def channel(
    service: Any, reach: Reach, target: Target, args: dict[str, Any]
) -> str:
    """Create or remove a channel, or let a creature listen or send on one."""
    name = text_of(args, "name").lstrip("#")
    do = text_of(args, "do", required=False) or "create"
    if do == "remove":
        await topology.remove_channel(service, target.session_id, name)
        return f"#{name} is gone. If the graph fell apart, kt_look shows its parts."
    if do != "create":
        raise InvalidRequestError("args.do is 'create' or 'remove'")
    known = {
        c["name"] for c in await topology.list_channels(service, target.session_id)
    }
    if name not in known:
        about = text_of(args, "description", required=False)
        await topology.add_channel(service, target.session_id, name, description=about)
    for direction in ("listen", "send"):
        for member in _names(args, direction):
            creature = _member(service, target.session_id, member)
            await topology.wire_creature(
                service, target.session_id, creature.creature_id, name, direction
            )
    return f"#{name} is ready in {target.name}."


async def wire(service: Any, reach: Reach, target: Target, args: dict[str, Any]) -> str:
    """Pass each answer of a creature on to another one, or stop doing that."""
    source = target.creature
    to = text_of(args, "to")
    if not args.get("remove"):
        await wiring.wire_output(service, source.creature_id, to)
        return f"Every answer of {source.name} now goes to {to}."
    receiver = _member(service, target.session_id, to)
    edges = wiring.list_output_wiring(service, source.creature_id)
    names = (receiver.name, receiver.creature_id, to)
    found = [edge["id"] for edge in edges if edge.get("to") in names]
    if not found:
        raise NotFoundError(f"{source.name} has no wire to {to}")
    for edge_id in found:
        await wiring.unwire_output(service, source.creature_id, edge_id)
    return f"Answers of {source.name} no longer go to {to}."


def _names(args: dict[str, Any], key: str) -> list[str]:
    value = args.get(key) or []
    if isinstance(value, str):
        value = [value]
    return [str(name).lstrip("#") for name in value]


def _member(service: Any, session_id: str, name: str) -> Any:
    try:
        return find_addressed(service, session_id, name)
    except KeyError as exc:
        raise NotFoundError(f"No creature {name!r} in this session") from exc


ACTIONS = {
    "add_creature": add_creature,
    "remove_creature": remove_creature,
    "channel": channel,
    "wire": wire,
}

__all__ = ["ACTIONS"]
