"""``group_channel`` — channel CRUD + per-creature wiring.

The ``direction`` argument toggles the target's edge, not the caller's.
``direction="listen"`` makes ``creature_id`` listen; ``direction="send"``
allows that target to send; ``direction="both"`` does the two in one call.
``creature_ids`` names several targets. The privileged caller wires on
their behalf.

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
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.events import EngineEvent, EventKind
from kohakuterrarium.terrarium.session.precopy import topology_change
from kohakuterrarium.terrarium.tools.context import (
    GroupContext,
    cross_cluster_target_error,
    resolve_group_target,
    team_ids,
)
from kohakuterrarium.terrarium.tools.common import (
    err,
    missing_channel_error,
    ok,
    resolve_or_error,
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
class GroupChannelTool(BaseTool):
    needs_context = True

    @property
    def tool_name(self) -> str:
        return "group_channel"

    @property
    def description(self) -> str:
        return (
            "Create, delete or rewire channels in your group. Use it to set up "
            "broadcast routes between creatures. Not for output wires - use "
            "group_wire."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["create", "delete", "wire", "unwire"],
                },
                "channel": {"type": "string"},
                "description": {"type": "string"},
                "creature_id": {"type": "string"},
                "creature_ids": {"type": "array", "items": {"type": "string"}},
                "direction": {"type": "string", "enum": ["send", "listen", "both"]},
            },
            "required": ["action", "channel"],
        }

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        gctx, err_result = resolve_or_error(context, require_privileged=False)
        if err_result is not None:
            return err_result
        action = (args.get("action") or "").strip()
        channel = (args.get("channel") or "").strip()
        if not action or not channel:
            return err("action and channel are required")

        if action == "create":
            if channel in gctx.graph.channels:
                return err(f"channel {channel!r} already exists in your graph")
            try:
                info = await gctx.engine.add_channel(
                    gctx.graph.graph_id,
                    channel,
                    description=args.get("description", "") or "",
                )
            except Exception as exc:
                return err(f"add_channel failed: {exc}")
            return ok(
                {
                    "created": info.name,
                    "caller_graph_id": gctx.caller.graph_id,
                }
            )

        if action == "delete":
            if channel not in gctx.graph.channels:
                return err(
                    f"channel {channel!r} not in your graph; "
                    f"available: {sorted(gctx.graph.channels)}"
                )
            outsiders = _outsiders_on(gctx, channel)
            if outsiders:
                return err(
                    f"cannot delete {channel!r}: {outsiders} use it and are not "
                    "on your team"
                )
            try:
                delta = await gctx.engine.remove_channel(gctx.graph.graph_id, channel)
            except Exception as exc:
                return err(f"remove_channel failed: {exc}")
            return ok(
                {
                    "deleted": channel,
                    "caller_graph_id": gctx.caller.graph_id,
                    "delta_kind": delta.kind,
                }
            )

        targets: list[Any] = []
        for ident in _target_idents(args):
            try:
                target = resolve_group_target(gctx, ident)
            except Exception as exc:
                return err(str(exc))
            if target is None:
                return err(cross_cluster_target_error(gctx.engine, ident))
            targets.append(target)
        refusal = _team_wiring_error(gctx, targets, channel)
        if refusal:
            return err(refusal)
        directions = _DIRECTIONS.get((args.get("direction") or "").strip())
        if directions is None:
            return err("direction must be 'send', 'listen' or 'both'")
        apply = {"wire": wire_member, "unwire": _unwire}.get(action)
        if apply is None:
            return err(f"unknown action {action!r}")

        done: list[dict[str, Any]] = []
        single = len(targets) == 1 and len(directions) == 1
        for target in targets:
            for direction in directions:
                result = await apply(gctx, target, channel, direction)
                if single:
                    return result
                if result.error:
                    return err(
                        f"{action} stopped at {target.name!r} ({direction}): "
                        f"{result.error} Applied before it: {json.dumps(done, ensure_ascii=False)}"
                    )
                done.append(json.loads(result.output))
        return ok(
            {
                f"{action}d": channel,
                "edges": [
                    {key: edge[key] for key in edge if key in _EDGE_KEYS}
                    for edge in done
                ],
                "caller_graph_id": gctx.caller.graph_id,
            }
        )


_DIRECTIONS = {"send": ("send",), "listen": ("listen",), "both": ("send", "listen")}
_EDGE_KEYS = ("creature_id", "direction", "merged", "delta_kind")


def _outsiders_on(gctx: GroupContext, channel: str) -> list[str]:
    """Members on ``channel`` a non-privileged caller has no say over."""
    if getattr(gctx.caller, "is_privileged", False):
        return []
    mine = team_ids(gctx) | {gctx.caller.creature_id}
    edges = (gctx.graph.listen_edges, gctx.graph.send_edges)
    users = {cid for edge in edges for cid, names in edge.items() if channel in names}
    return sorted(users - mine)


def _team_wiring_error(gctx: GroupContext, targets: list[Any], channel: str) -> str:
    """Why a non-privileged caller may not rewire ``targets``; empty when it may.

    It rewires itself and its team, on a channel it is on or that only its
    team uses.
    """
    if getattr(gctx.caller, "is_privileged", False):
        return ""
    caller = gctx.caller
    mine = team_ids(gctx) | {caller.creature_id}
    strangers = sorted(t.name for t in targets if t.creature_id not in mine)
    if strangers:
        return (
            "you can only wire yourself and creatures you spawned, or that they "
            f"spawned; not {strangers}"
        )
    return team_channel_error(gctx, channel)


def team_channel_error(gctx: GroupContext, channel: str) -> str:
    """Why a non-privileged caller may not put its team on ``channel``."""
    caller = gctx.caller
    on_it = channel in caller.listen_channels or channel in caller.send_channels
    if on_it or channel not in gctx.graph.channels:
        return ""
    outsiders = _outsiders_on(gctx, channel)
    if outsiders:
        return (
            f"channel {channel!r} belongs to {outsiders}, who are not on your "
            "team, and you are not on it; create a channel for your team"
        )
    return ""


def _target_idents(args: dict[str, Any]) -> list[str]:
    """The targets a wire/unwire call names, without repeats, in order."""
    named = [args.get("creature_id"), *(args.get("creature_ids") or [])]
    idents = list(dict.fromkeys(str(n).strip() for n in named if n))
    return idents or [""]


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
        return err(
            f"channel {channel!r} not in your graph; "
            f"available: {sorted(graph.channels)}"
        )

    def change(state: _topo.TopologyState) -> _topo.TopologyDelta:
        # Removing one direction may split the graph. Paired-edge disconnect would
        # remove too much, so only this edge goes before connectivity is checked.
        if direction == "listen":
            _topo.set_listen(state, target.creature_id, channel, listening=False)
        else:
            _topo.set_send(state, target.creature_id, channel, sending=False)
        return _topo._normalize_components(
            state,
            state.graph_of(target.creature_id),
            affected={gctx.caller.creature_id, target.creature_id},
        )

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
