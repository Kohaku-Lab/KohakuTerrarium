"""``group_channel`` — channel CRUD + per-creature wiring.

The ``direction`` argument toggles the target's edge: ``"listen"`` makes it
listen, ``"send"`` lets it send, ``"both"`` does the two in one call. The
target is the caller unless ``creature_id`` or ``creature_ids`` names others.

When the wire crosses graph boundaries (target is in a different
graph — typically a freshly-spawned worker still in its own singleton
graph), the call routes through :meth:`Terrarium.connect` which merges
the two graphs and pairs the caller as the counterparty (caller sends
when target listens; caller listens when target sends).
"""

import json
from typing import Any

import kohakuterrarium.terrarium.channels.lifecycle as _lifecycle
import kohakuterrarium.terrarium.channels.channels as _channels
import kohakuterrarium.terrarium.graph.topology as _topo
from kohakuterrarium.builtins.tool_catalog import register_builtin
from kohakuterrarium.modules.tool.base import ToolResult
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.events import EngineEvent, EventKind
from kohakuterrarium.terrarium.session.precopy import topology_change
from kohakuterrarium.terrarium.tools.base import GroupTool
from kohakuterrarium.terrarium.tools.common import (
    err,
    missing_channel_error,
    ok,
    resolve_target_or_error,
)
from kohakuterrarium.terrarium.tools.context import GroupContext
from kohakuterrarium.terrarium.tools.deliver import deliver_direct
from kohakuterrarium.terrarium.tools.permission import (
    change_channel_refusal,
    join_refusal,
    leave_refusal,
    outsiders_on,
    split_refusal,
)


def _emit_intra_graph_wire_event(gctx: GroupContext, target_id: str) -> None:
    """Refresh caller and target prompts after an intra-graph edge change.

    Cross-graph operations route through engine methods that emit their own event.
    """
    gctx.engine._emit(
        EngineEvent(
            kind=EventKind.TOPOLOGY_CHANGED,
            graph_id=gctx.caller.graph_id,
            payload={
                "kind": "nothing",
                "old_graph_ids": [gctx.caller.graph_id],
                "new_graph_ids": [gctx.caller.graph_id],
                "affected": sorted({gctx.caller.creature_id, target_id}),
            },
        )
    )


@register_builtin("group_channel")
class GroupChannelTool(GroupTool):
    @property
    def tool_name(self) -> str:
        return "group_channel"

    @property
    def description(self) -> str:
        return (
            "Create, change, delete, join or leave channels. Use it to set up broadcast "
            "routes between creatures. Not for output wires - use group_wire."
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["create", "update", "delete", "wire", "unwire"],
                },
                "channel": {"type": "string"},
                "description": {"type": "string"},
                "closed": {
                    "type": "boolean",
                    "description": "Only its creator's side adds members",
                },
                "creature_id": {
                    "type": "string",
                    "description": "Who to wire or unwire; default you",
                },
                "creature_ids": {"type": "array", "items": {"type": "string"}},
                "direction": {"type": "string", "enum": ["send", "listen", "both"]},
            },
            "required": ["action", "channel"],
        }

    async def _run(self, gctx: GroupContext, args: dict[str, Any]) -> ToolResult:
        action = (args.get("action") or "").strip()
        channel = (args.get("channel") or "").strip()
        if not action or not channel:
            return err("action and channel are required")
        match action:
            case "create":
                return await _create(gctx, channel, args)
            case "update":
                return await _update(gctx, channel, args)
            case "delete":
                return await _delete(gctx, channel)
            case "wire" | "unwire":
                return await _rewire(gctx, action, channel, args)
        return err(f"unknown action {action!r}")


def _closed_argument(args: dict[str, Any]) -> bool | None:
    closed = args.get("closed")
    return None if closed is None else bool(closed)


def _unknown_channel(gctx: GroupContext, channel: str) -> ToolResult:
    return err(
        f"channel {channel!r} not in your graph; "
        f"available: {sorted(gctx.graph.channels)}"
    )


async def _create(gctx: GroupContext, channel: str, args: dict[str, Any]) -> ToolResult:
    if channel in gctx.graph.channels:
        return err(f"channel {channel!r} already exists in your graph")
    try:
        info = await gctx.engine.add_channel(
            gctx.graph.graph_id,
            channel,
            description=args.get("description") or "",
            creator=gctx.caller.creature_id,
            closed=_closed_argument(args),
        )
    except Exception as exc:
        return err(f"add_channel failed: {exc}")
    return ok({"created": info.name, "caller_graph_id": gctx.caller.graph_id})


async def _update(gctx: GroupContext, channel: str, args: dict[str, Any]) -> ToolResult:
    if channel not in gctx.graph.channels:
        return _unknown_channel(gctx, channel)
    description, closed = args.get("description"), _closed_argument(args)
    if description is None and closed is None:
        return err("action='update' needs description or closed")
    refusal = change_channel_refusal(gctx, channel)
    if refusal:
        return err(refusal)
    info = await gctx.engine.update_channel(
        gctx.graph.graph_id, channel, description=description, closed=closed
    )
    return ok(
        {"updated": channel, "description": info.description, "closed": info.closed}
    )


async def _delete(gctx: GroupContext, channel: str) -> ToolResult:
    if channel not in gctx.graph.channels:
        return _unknown_channel(gctx, channel)
    graph_id = gctx.graph.graph_id
    refusal = change_channel_refusal(gctx, channel) or split_refusal(
        gctx,
        lambda state: _topo.remove_channel(state, graph_id, channel),
        f"Deleting `{channel}`",
    )
    if refusal:
        return err(refusal)
    outsiders = outsiders_on(gctx, channel)
    try:
        delta = await gctx.engine.remove_channel(graph_id, channel)
    except Exception as exc:
        return err(f"remove_channel failed: {exc}")
    told = _tell_outsiders(gctx, outsiders, f"I deleted channel `{channel}`.")
    return ok(
        {
            "deleted": channel,
            "caller_graph_id": gctx.caller.graph_id,
            "delta_kind": delta.kind,
            **({"told": told} if told else {}),
        }
    )


async def _rewire(
    gctx: GroupContext, action: str, channel: str, args: dict[str, Any]
) -> ToolResult:
    targets: list[Any] = []
    for ident in _target_idents(args) or [gctx.caller.creature_id]:
        target, failed = resolve_target_or_error(gctx, ident)
        if failed is not None:
            return failed
        targets.append(target)
    directions = _DIRECTIONS.get((args.get("direction") or "").strip())
    if directions is None:
        return err("direction must be 'send', 'listen' or 'both'")
    if channel not in gctx.graph.channels:
        only = targets[0].name if len(targets) == 1 else None
        return missing_channel_error(gctx.graph, channel, target_name=only)
    if action == "wire":
        refusal = join_refusal(gctx, targets, channel)
    else:
        leaving = [(t.creature_id, d) for t in targets for d in directions]
        refusal = leave_refusal(gctx, targets, channel) or split_refusal(
            gctx,
            lambda state: _drop_edges(state, channel, leaving),
            f"Leaving `{channel}`",
        )
    if refusal:
        return err(refusal)
    apply = wire_member if action == "wire" else _unwire
    before = set(outsiders_on(gctx, channel))

    done: list[dict[str, Any]] = []
    single = len(targets) == 1 and len(directions) == 1
    failure: ToolResult | None = None
    for target, direction in ((t, d) for t in targets for d in directions):
        result = await apply(gctx, target, channel, direction)
        if result.error:
            failure = (
                result
                if single
                else err(
                    f"{action} stopped at {target.name!r} ({direction}): "
                    f"{result.error} Applied before it: "
                    f"{json.dumps(done, ensure_ascii=False)}"
                )
            )
            break
        done.append(json.loads(result.output))
    removed = {edge["creature_id"] for edge in done} & before
    if action == "unwire" and removed:
        lost = " or ".join(_ACCESS[direction] for direction in directions)
        _tell_outsiders(
            gctx,
            sorted(removed),
            f"You no longer {lost} channel `{channel}`: it is my team's and I took "
            "you off it.",
        )
    if failure is not None:
        return failure
    if single:
        return ok(done[0])
    return ok(
        {
            f"{action}d": channel,
            "edges": [
                {key: edge[key] for key in edge if key in _EDGE_KEYS} for edge in done
            ],
            "caller_graph_id": gctx.caller.graph_id,
        }
    )


def _tell_outsiders(gctx: GroupContext, ids: list[str], message: str) -> list[str]:
    """Send ``message`` to the running creatures of ``ids``; return their names."""
    told = []
    for creature in map(gctx.engine._creatures.get, ids):
        if creature is not None and creature.is_running:
            deliver_direct(gctx.caller, creature, message, "group_channel")
            told.append(creature.name)
    return told


_DIRECTIONS = {"send": ("send",), "listen": ("listen",), "both": ("send", "listen")}
_ACCESS = {"send": "send on", "listen": "listen to"}
_EDGE_KEYS = ("creature_id", "direction", "merged", "delta_kind")


def _target_idents(args: dict[str, Any]) -> list[str]:
    """The targets a wire/unwire call names, without repeats, in order."""
    named = [args.get("creature_id"), *(args.get("creature_ids") or [])]
    return list(dict.fromkeys(str(n).strip() for n in named if n))


async def wire_member(
    gctx: GroupContext,
    target: Any,
    channel: str,
    direction: str,
) -> ToolResult:
    """Give ``target`` a listen or send edge on an existing channel."""
    graph = gctx.graph
    if channel not in graph.channels:
        return missing_channel_error(graph, channel, target_name=target.name)
    # Cross-graph wiring merges the graphs; the caller takes the role opposite
    # the requested target direction.
    if target.graph_id != graph.graph_id:
        sender = gctx.caller if direction == "listen" else target
        receiver = target if direction == "listen" else gctx.caller
        try:
            await gctx.engine.connect(
                sender.creature_id,
                receiver.creature_id,
                channel=channel,
            )
        except Exception as exc:
            return err(f"cross-graph wire failed: {exc}")
        return ok(
            {
                "wired": channel,
                "creature_id": target.creature_id,
                "direction": direction,
                "caller_graph_id": gctx.caller.graph_id,
                "merged": True,
            }
        )

    env = gctx.engine._environments.get(graph.graph_id)
    registry = getattr(env, "shared_channels", None) if env is not None else None
    if direction == "listen":
        _topo.set_listen(
            gctx.engine._topology, target.creature_id, channel, listening=True
        )
        if registry is not None:
            _channels.inject_channel_trigger(
                target.agent,
                subscriber_id=record_key(target),
                channel_name=channel,
                registry=registry,
                ignore_sender=target.name,
                ignore_sender_id=target.creature_id,
            )
        if channel not in target.listen_channels:
            target.listen_channels.append(channel)
    else:
        _topo.set_send(gctx.engine._topology, target.creature_id, channel, sending=True)
        if channel not in target.send_channels:
            target.send_channels.append(channel)
    _emit_intra_graph_wire_event(gctx, target.creature_id)
    await gctx.engine.checkpoint_graph(graph.graph_id)
    return ok(
        {
            "wired": channel,
            "creature_id": target.creature_id,
            "direction": direction,
            "caller_graph_id": gctx.caller.graph_id,
        }
    )


async def _unwire(
    gctx: GroupContext,
    target: Any,
    channel: str,
    direction: str,
) -> ToolResult:
    if target.graph_id != gctx.graph.graph_id:
        return err(f"target {target.name!r} is not in your graph; nothing to unwire")
    graph = gctx.graph
    if channel not in graph.channels:
        return _unknown_channel(gctx, channel)

    def change(state: _topo.TopologyState) -> _topo.TopologyDelta:
        return _drop_edges(state, channel, [(target.creature_id, direction)])

    try:
        async with topology_change(gctx.engine, [target.graph_id], change):
            graph_id = target.graph_id
            delta = change(gctx.engine._topology)
            _drop_edge(target, channel, direction)
            if delta.kind == "split":
                _lifecycle.apply_split_bookkeeping(gctx.engine, delta)
            else:
                _emit_intra_graph_wire_event(gctx, target.creature_id)
    except KeyError as exc:
        return err(f"nothing to unwire: {exc.args[0]}")
    for changed in delta.new_graph_ids if delta.kind == "split" else [graph_id]:
        await gctx.engine.checkpoint_graph(changed)
    await gctx.engine._drain_drive_topology()

    return ok(
        {
            "unwired": channel,
            "creature_id": target.creature_id,
            "direction": direction,
            "caller_graph_id": gctx.caller.graph_id,
            "delta_kind": delta.kind,
        }
    )


def _drop_edges(
    state: _topo.TopologyState, channel: str, edges: list[tuple[str, str]]
) -> _topo.TopologyDelta:
    """Remove single listen or send edges, then split what no longer connects."""
    for creature_id, direction in edges:
        if direction == "listen":
            _topo.set_listen(state, creature_id, channel, listening=False)
        else:
            _topo.set_send(state, creature_id, channel, sending=False)
    ids = {creature_id for creature_id, _ in edges}
    graph = state.graph_of(edges[0][0])
    return _topo._normalize_components(state, graph, affected=ids)


def _drop_edge(target: Any, channel: str, direction: str) -> None:
    """Take a removed topology edge off the live creature."""
    if direction == "listen":
        _channels.remove_channel_trigger(
            target.agent, subscriber_id=record_key(target), channel_name=channel
        )
        if channel in target.listen_channels:
            target.listen_channels.remove(channel)
    elif channel in target.send_channels:
        target.send_channels.remove(channel)
