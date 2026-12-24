"""Changes of the graph of a session: creatures, channels and wires."""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.laboratory.bundle import push_bundle
from kohakuterrarium.studio.manage.change.subject import Action, Subject
from kohakuterrarium.studio.node.sessions.here import is_session_here
from kohakuterrarium.studio.sessions import lifecycle, topology
from kohakuterrarium.studio.sessions.registry import session_pwd
from kohakuterrarium.terrarium.config import CreatureConfig
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.terrarium.tools.across import later_text
from kohakuterrarium.terrarium.tools.spawn_elsewhere import packed_config


async def add_creature(service: Any, subject: Subject, args: dict[str, Any]) -> str:
    """Start a creature beside the one that is named, on the machine of that one."""
    name, graph_id = args["name"], subject.graph_id
    channels = {way: args[way] for way in ("listen", "send")}
    if is_session_here(service, graph_id):
        folder = session_pwd(service, graph_id)
        config = CreatureConfig(
            name=name,
            config_data={"name": name, "base_config": args["ref"]},
            base_dir=Path(folder) if folder else Path.cwd(),
            listen_channels=channels["listen"],
            send_channels=channels["send"],
        )
        await lifecycle.add_creature(service, graph_id, config)
    else:
        place = await _brought_to(service, graph_homes(service)[graph_id], args["ref"])
        config = CreatureConfig(
            name=name,
            config_data={"name": name, "base_config": place},
            base_dir=Path.cwd(),
        )
        added = await lifecycle.add_creature(service, graph_id, config)
        for way, names in channels.items():
            for channel in names:
                await topology.wire_creature(service, graph_id, added, channel, way)
    return f"{name} has joined {subject.session}. Write to it to give it work."


async def _brought_to(service: Any, node: str, ref: str) -> str:
    """Where the machine ``node`` finds the creature ``ref`` of this computer."""
    packed = await asyncio.to_thread(packed_config, ref)
    if "ref" in packed:
        return packed["ref"]
    root = await push_bundle(service.host, node, packed["folder"], packed["files"])
    return "/".join(filter(None, (root, packed["path"])))


async def remove_creature(service: Any, subject: Subject, args: dict[str, Any]) -> str:
    waiting = await lifecycle.remove_creature(
        service,
        subject.session_id,
        subject.creature_id,
        subtree=bool(args.get("with_its_team")),
    )
    said = f"{subject.creature} has left {subject.session}."
    return f"{said} {later}" if (later := later_text(waiting or ())) else said


async def channel(service: Any, subject: Subject, args: dict[str, Any]) -> str:
    """Create or remove a channel, or let creatures listen or send on one."""
    name, session_id = args["name"], subject.session_id
    if args["do"] == "remove":
        await topology.remove_channel(service, session_id, name)
        return f"#{name} is gone. If the graph fell apart, kt_look shows its parts."
    known = {c["name"] for c in await topology.list_channels(service, session_id)}
    if name not in known:
        await topology.add_channel(
            service, session_id, name, description=args["description"]
        )
    for way in ("listen", "send"):
        for creature_id, graph_id in args[way]:
            await topology.wire_creature(service, graph_id, creature_id, name, way)
    return f"#{name} is ready in {subject.session}."


async def wire(service: Any, subject: Subject, args: dict[str, Any]) -> str:
    """Pass each answer of a creature on to another one, or stop doing that."""
    source, to = subject.creature_id, args["to"]
    if not args.get("remove"):
        await service.wire_output(source, to)
        return f"Every answer of {subject.creature} now goes to {to}."
    edges = await service.list_output_wiring(source)
    found = [edge["id"] for edge in edges if edge.get("to") in args["known_as"]]
    if not found:
        raise NotFoundError(f"{subject.creature} has no wire to {to}")
    for edge_id in found:
        await service.unwire_output(source, edge_id)
    return f"Answers of {subject.creature} no longer go to {to}."


ACTIONS: dict[str, Action] = {
    "add_creature": add_creature,
    "remove_creature": remove_creature,
    "channel": channel,
    "wire": wire,
}

__all__ = ["ACTIONS"]
