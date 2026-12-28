"""Caller resolution for the group_* tool surface.

Group tools take no graph_id / creature_id self-reference — the caller
is implicit (it's whoever's running the tool). This module turns the
generic :class:`ToolContext` into a :class:`GroupContext` carrying:

- the live :class:`Terrarium` engine,
- the calling :class:`Creature`,
- its current graph topology,

and computes the caller's local group (the live members of its graph).
"""

import weakref
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.host_resources import TERRARIUM_ENGINE_KEY
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session.machines.holder import HOST_NODE, TEAM_KEY
from kohakuterrarium.terrarium.graph.identity import (
    CallerGraphNotFoundError,
    GraphIdentityError,
    UnknownCallerError,
    resolve_local_graph_target,
)
from kohakuterrarium.terrarium.graph.ownership import kin_elsewhere
from kohakuterrarium.terrarium.tools.changes import LocalChanges

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.creature.host import Creature
    from kohakuterrarium.terrarium.engine.engine import Terrarium
    from kohakuterrarium.terrarium.graph.topology import GraphTopology


class GroupToolError(Exception):
    """Raised by group tools to surface a clean error to the model."""


@dataclass
class GroupContext:
    """Resolved tool-call context: the engine, the caller and its graph.

    ``changes`` carries out what a tool does to the graph. ``network`` is the
    ``network_policy`` of a sandbox that holds the caller.
    """

    engine: "Terrarium"
    caller: "Creature"
    graph: "GraphTopology"
    changes: Any = None
    network: Any = None

    def __post_init__(self) -> None:
        if self.changes is None:
            self.changes = LocalChanges(self.engine)


def engine_of(environment: Any) -> "Terrarium | None":
    """The live engine whose graph an environment belongs to."""
    engine_ref = environment.get(TERRARIUM_ENGINE_KEY)
    return engine_ref() if isinstance(engine_ref, weakref.ref) else engine_ref


def resolve_group_context(
    ctx: ToolContext | None, *, require_privileged: bool = False
) -> GroupContext:
    """Resolve the calling creature in the live engine.

    ``require_privileged=True`` rejects every other caller. The group tools
    accept any engine creature and ask :mod:`.permission` what it may do.

    Raises :class:`GroupToolError` with a model-shaped message when
    the caller cannot be reached or fails the privilege check.
    """
    if ctx is None or ctx.environment is None:
        raise GroupToolError("group tools require a tool context with an environment")
    engine = engine_of(ctx.environment)
    if engine is None:
        raise GroupToolError("group tools require a live terrarium engine")
    caller_id = getattr(ctx, "creature_id", None)
    if not isinstance(caller_id, str) or not caller_id:
        raise GroupToolError(
            "group tools require ToolContext.creature_id; legacy name-only "
            "contexts are not safe to route"
        )
    caller = engine._creatures.get(caller_id)
    if caller is None or caller.creature_id != caller_id:
        error = UnknownCallerError(caller_id)
        raise GroupToolError(str(error)) from error
    if require_privileged and not getattr(caller, "is_privileged", False):
        raise GroupToolError("this tool is only callable by privileged creatures")
    graph_id = engine._topology.creature_to_graph.get(caller_id)
    graph = engine._topology.graphs.get(graph_id or "")
    if graph is None or caller_id not in graph.creature_ids:
        error = CallerGraphNotFoundError(caller_id, graph_id)
        raise GroupToolError(str(error)) from error
    network = ctx.runtime_services.get("network_policy")
    return GroupContext(engine=engine, caller=caller, graph=graph, network=network)


def model_of_caller(ctx: ToolContext | None) -> str | None:
    """The canonical name of the model that wrote this call, when that is known.

    What a sub-agent writes is by a model of its own, which the context does not name.
    """
    if ctx is None or ctx.subagent:
        return None
    answering_model = getattr(ctx.agent, "answering_model", None)
    return (answering_model() or None) if answering_model is not None else None


def compute_group(ctx: GroupContext) -> dict[str, "Creature"]:
    """Return live creatures in the caller's graph, keyed by runtime ID."""
    out: dict[str, "Creature"] = {}
    for creature_id in ctx.graph.creature_ids:
        creature = ctx.engine._creatures.get(creature_id)
        if creature is not None and creature.creature_id == creature_id:
            out[creature_id] = creature
    return out


def resolve_group_target(gctx: GroupContext, identifier: str) -> "Creature":
    """Resolve a unique target inside the exact runtime caller's graph.

    Resolution errors are preserved as :class:`GroupToolError` so ambiguous,
    cross-graph, and unknown targets all fail closed rather than silently
    selecting a similarly named creature.
    """
    try:
        resolved = resolve_local_graph_target(
            gctx.engine._topology,
            gctx.engine._creatures,
            caller_id=gctx.caller.creature_id,
            target=identifier,
        )
    except GraphIdentityError as exc:
        raise GroupToolError(str(exc)) from exc
    return gctx.engine._creatures[resolved.target_id]


def machine_links(engine: "Terrarium", graph_id: str) -> dict[str, list[str]]:
    """Other machines that hold a part of the graph, with the channels between.

    One that only has a creator or child of a member shares no channel, nor does one
    that is away since before this process and is known from the session file.
    """
    adapter = getattr(engine, "_broadcast_adapter", None)
    links = dict(adapter.links_of(graph_id)) if adapter is not None else {}
    graph = engine._topology.graphs.get(graph_id) if adapter is not None else None
    for creature_id in graph.creature_ids if graph is not None else ():
        for machine in kin_elsewhere(engine, creature_id).get("machines", ()):
            links.setdefault(machine, ())
    for machine in _saved_machines(engine, graph_id) if adapter is not None else ():
        links.setdefault(machine, ())
    return {machine: sorted(links[machine]) for machine in sorted(links)}


def machine_label(machine: str) -> str:
    """What a machine is called in words."""
    return "the host" if machine == HOST_NODE else machine


def _saved_machines(engine: "Terrarium", graph_id: str) -> set[str]:
    """The other machines of the team that the graph's session file names."""
    store = engine._session_stores.get(graph_id)
    team = store.meta.get(TEAM_KEY) if store is not None else None
    return {one["on_node"] for one in team or ()} - {HOST_NODE}


def waiting_messages(engine: "Terrarium", creature_id: str) -> list[str]:
    """Where messages of a creature wait to go, one entry for each."""
    senders = (
        getattr(engine, "_group_link", None),
        getattr(engine, "_broadcast_adapter", None),
    )
    places = [
        place
        for sender in senders
        if sender is not None
        for place in sender.waiting_of(creature_id)
    ]
    wires = getattr(engine, "_output_wire_adapter", None)
    for one in wires.waiting_of(creature_id) if wires is not None else ():
        at = f" on {one['machine']}" if one["machine"] else ", who is coming back"
        places.append(f"{one['to']}{at} (your output)")
    return places


def engine_is_in_cluster(engine: "Terrarium") -> bool:
    """Whether creatures on other machines can belong to a team of this engine.

    The adapters a node hangs on its engine know it; an engine without them runs
    alone.
    """
    wires = getattr(engine, "_output_wire_adapter", None)
    if wires is not None:
        return getattr(wires, "has_peers", True)
    return getattr(engine, "_broadcast_adapter", None) is not None
