"""What the host asks of the machines for the group tools of a graph on several."""

import asyncio
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.laboratory.delivery.seen import SeenMessages
from kohakuterrarium.session.machines.taken_in import note_taken_in, was_taken_in
from kohakuterrarium.session.unread_mail import until_kept
from kohakuterrarium.terrarium.attention.earlier import will_join
from kohakuterrarium.terrarium.attention.hearers import tell_listeners
from kohakuterrarium.terrarium.drive.tools.common import DriveCall
from kohakuterrarium.terrarium.drive.tools.registration import DRIVE_TOOLS
from kohakuterrarium.terrarium.graph.ownership import kin_elsewhere
from kohakuterrarium.terrarium.graph.part import graph_part
from kohakuterrarium.terrarium.multi_node.group.joined import joined_context
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.tools.changes import ChangeRefused, LocalChanges
from kohakuterrarium.terrarium.tools.deliver import deliver_direct
from kohakuterrarium.utils.deferred import deferred

usable_models = deferred("kohakuterrarium.llm.presets.usable:usable_models")

PART = "group.part"
DELIVER = "group.deliver"
CHANGE = "group.change"
DRIVES = "group.drives"
EARLIER = "group.earlier"
KIN = "group.kin"
MONEY = "group.money"
ALLOW_MORE = "group.allow_more"
MODELS = "group.models"

_CHANGES = frozenset(
    {
        "adopt",
        "control",
        "create_channel",
        "delete_channel",
        "remove",
        "unwire",
        "unwire_output",
        "update_channel",
        "wire",
        "wire_output",
    }
)

_seen = SeenMessages()


@dataclass(frozen=True)
class RemoteSender:
    """The creature of another machine a message comes from."""

    name: str
    is_guest: bool = False
    # Known only of the creator of the one it writes to.
    creature_id: str | None = None


@node_op(PART)
async def part(
    service: LocalTerrariumService,
    *,
    creature_id: str | None = None,
    graph_id: str | None = None,
) -> dict[str, Any] | None:
    """This machine's part of a graph, or of the graph a creature is in.

    While something still comes into it, ``coming`` is true: some may not run yet.
    """
    engine = service.engine
    if creature_id is not None:
        graph_id = engine._topology.creature_to_graph.get(creature_id)
    graph = engine._topology.graphs.get(graph_id or "")
    if graph is None:
        return None
    told = graph_part(engine, graph)
    for one in told["creatures"]:
        if (creature := engine._creatures.get(one["creature_id"])) is not None:
            one["money"] = await engine.money.told(creature)
    told["coming"] = engine.arrivals.is_coming(graph.graph_id)
    return told


@node_op(DELIVER)
async def deliver(
    service: LocalTerrariumService,
    *,
    creature_id: str,
    sender: str,
    from_guest: bool,
    message: Any,
    message_id: str,
    kind: str = "group_send",
) -> str:
    """Give a message of a group tool to a creature here; why not, or empty.

    One that is sent again counts once; for a creature whose session is being resumed
    it waits until the file of that can tell.
    """
    key = (creature_id, message_id)
    if key in _seen:
        with suppress(KeyError):
            await until_kept(service.engine.get_creature(creature_id).agent)
        return ""
    await service.engine.until_restored(creature_id)
    target = service.engine.get_creature(creature_id)
    store = getattr(target.agent, "session_store", None)
    if await was_taken_in(store, message_id) or key in _seen:
        await until_kept(target.agent)
        return ""
    if not target.is_running:
        return f"target {target.name!r} is not running"
    with _seen.taking(key):
        creator = kin_elsewhere(service.engine, creature_id).get("creator")
        known = target.parent_creature_id if sender == creator else None
        source = RemoteSender(sender, from_guest, known)
        deliver_direct(source, target, message, kind, other_machine=True)
    note_taken_in(store, message_id)
    await until_kept(target.agent)
    return ""


@node_op(CHANGE)
async def change(
    service: LocalTerrariumService, *, change: str, args: dict[str, Any]
) -> dict[str, Any]:
    """Do one step of a change that the host allowed.

    The other machines know who listens here now when it answers.
    """
    if change not in _CHANGES:
        raise ChangeRefused(f"this machine does not know the change {change!r}")
    done = await getattr(LocalChanges(service.engine), change)(**args)
    await tell_listeners(service.engine)
    return done


@node_op(EARLIER)
async def earlier(
    service: LocalTerrariumService,
    *,
    creature_id: str,
    channel: str,
    rows: list[dict[str, Any]],
    task_follows: bool = False,
) -> None:
    """Take in what a channel has that a creature here will join."""
    creature = service.engine.get_creature(creature_id)
    will_join(creature, channel, rows=rows, task_follows=task_follows)


@node_op(DRIVES)
async def drives(
    service: LocalTerrariumService,
    *,
    tool: str,
    args: dict[str, Any],
    caller_id: str,
    graph_id: str,
    parts: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Use a Drive tool here for a creature of another machine of the graph.

    ``parts`` is the whole graph as the host knows it. None when the Drive that
    ``args`` name is not here.
    """
    gctx = joined_context(parts, caller_id)
    runtime = service.engine._drive_runtime
    manager = runtime.manager_for(graph_id) if runtime is not None else None
    if gctx is None or manager is None:
        return None
    gctx.caller.graph_id = graph_id
    call = DriveCall(manager, runtime, gctx)
    result = await DRIVE_TOOLS[tool].run_for(call, args)
    if result is None:
        return None
    return {
        "output": result.output,
        "error": result.error,
        "metadata": result.metadata,
        "cards": gctx.caller.cards,
    }


@node_op(MONEY)
async def money(
    service: LocalTerrariumService, *, to: str, word: str, value: Any
) -> bool:
    """Take a word on the money of a team for a creature here."""
    return await service.engine.money.hear(to, word, value)


@node_op(ALLOW_MORE)
async def allow_more(service: LocalTerrariumService, *, to: str, held: str) -> bool:
    """Raise the limit of a creature here, which holds one on another machine."""
    return await service.engine.money.allow(to, held)


@node_op(MODELS)
async def models(service: LocalTerrariumService) -> list[dict[str, Any]]:
    """The models that a creature can be started with on this machine alone."""
    return [one.to_dict() for one in await asyncio.to_thread(usable_models)]


@node_op(KIN)
async def kin(service: LocalTerrariumService, *, kin: dict[str, Any]) -> None:
    """Take in which creatures here have a creator or children on other machines."""
    engine = service.engine
    before = getattr(engine, "_kin_elsewhere", {})
    engine._kin_elsewhere = kin
    for creature_id in {*before, *kin}:
        creature = engine._creatures.get(creature_id)
        if creature is not None and before.get(creature_id) != kin.get(creature_id):
            engine._emit_parent_link(creature, "elsewhere")


__all__ = [
    "ALLOW_MORE",
    "CHANGE",
    "DELIVER",
    "DRIVES",
    "EARLIER",
    "KIN",
    "MODELS",
    "MONEY",
    "PART",
    "RemoteSender",
]
