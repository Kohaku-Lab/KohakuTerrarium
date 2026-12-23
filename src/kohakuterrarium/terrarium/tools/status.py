"""``group_status`` — read snapshot of caller's group."""

from typing import Any

import kohakuterrarium.terrarium.tools.hooks as group_hooks
from kohakuterrarium.builtins.tool_catalog import register_builtin
from kohakuterrarium.modules.tool.base import ToolResult
from kohakuterrarium.terrarium.spawn.budget import (
    may_spawn,
    room_below,
    spawn_limit,
)
from kohakuterrarium.terrarium.tools.base import GroupTool
from kohakuterrarium.terrarium.tools.common import serialize_channel_history
from kohakuterrarium.terrarium.tools.context import (
    GroupContext,
    compute_group,
    engine_is_in_cluster,
    machine_links,
)
from kohakuterrarium.terrarium.tools.permission import readable_channels
from kohakuterrarium.terrarium.tools.status_text import render_group_status


@register_builtin("group_status")
class GroupStatusTool(GroupTool):
    changes_nothing = True

    @property
    def tool_name(self) -> str:
        return "group_status"

    @property
    def description(self) -> str:
        return (
            "List your group: members, whose they are, channels, wires, room to grow. Use "
            "it before you dispatch work or change the group."
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "include_history": {
                    "type": "boolean",
                    "description": "Recent messages of your channels",
                },
                "history_limit": {"type": "integer", "description": "Default 10"},
                "include_spawnable": {
                    "type": "boolean",
                    "description": "What group_add_node can spawn; default true",
                },
            },
        }

    async def _run(self, gctx: GroupContext, args: dict[str, Any]) -> ToolResult:
        include_history = bool(args.get("include_history", False))
        history_limit = int(args.get("history_limit", 10) or 10)
        include_spawnable = bool(args.get("include_spawnable", True)) and may_spawn(
            gctx.caller
        )

        engine = gctx.engine
        graph = gctx.graph
        env = engine._environments.get(graph.graph_id)
        registry = getattr(env, "shared_channels", None) if env is not None else None

        group = compute_group(gctx)
        creatures: list[dict[str, Any]] = []
        for cid, c in group.items():
            creatures.append(
                {
                    "creature_id": cid,
                    "name": c.name,
                    "status": c.status,
                    "paused": getattr(c, "paused", False),
                    "killed": getattr(c, "killed", False),
                    "is_privileged": c.is_privileged,
                    "in_my_graph": cid in graph.creature_ids,
                    "parent_id": c.parent_creature_id,
                    "spawn_limit": spawn_limit(c),
                    "graph_id": c.graph_id,
                    "listen_channels": list(c.listen_channels),
                    "send_channels": list(c.send_channels),
                }
            )

        readable = readable_channels(gctx)
        channels: list[dict[str, Any]] = []
        for name in sorted(graph.channels):
            info = graph.channels[name]
            ch = registry.get(name) if registry is not None else None
            entry: dict[str, Any] = {
                "name": name,
                "description": info.description,
                "creator": info.creator,
                "closed": info.closed,
                "listeners": sorted(
                    cid
                    for cid, listens in graph.listen_edges.items()
                    if name in listens
                ),
                "senders": sorted(
                    cid for cid, sends in graph.send_edges.items() if name in sends
                ),
            }
            if include_history and ch is not None and name in readable:
                entry["history"] = serialize_channel_history(ch, history_limit)
                entry["history_total"] = len(getattr(ch, "history", []) or [])
            channels.append(entry)

        output_edges: list[dict[str, Any]] = []
        for cid in graph.creature_ids:
            try:
                edges = engine.list_output_wiring(cid)
            except Exception:
                edges = []
            for edge in edges:
                ed = dict(edge)
                ed["from"] = cid
                output_edges.append(ed)

        result: dict[str, Any] = {
            "graph_id": graph.graph_id,
            "self": {
                "creature_id": gctx.caller.creature_id,
                "name": gctx.caller.name,
                "is_privileged": gctx.caller.is_privileged,
            },
            "creatures": creatures,
            "channels": channels,
            "output_edges": output_edges,
            "machines": machine_links(engine, graph.graph_id),
            "in_cluster": engine_is_in_cluster(engine),
            "team": room_below(engine, gctx.caller),
            "max_creatures": graph.max_creatures,
            "outside": group_hooks.outside_names(engine),
        }

        if include_spawnable:
            result["spawnable"] = _list_spawnable_for_caller(gctx)

        return ToolResult(output=render_group_status(result), exit_code=0)


def _list_spawnable_for_caller(gctx: GroupContext) -> list[dict[str, Any]]:
    workspace = group_hooks.resolve_workspace(gctx.engine, gctx.caller)
    return group_hooks.list_spawnable(workspace)
