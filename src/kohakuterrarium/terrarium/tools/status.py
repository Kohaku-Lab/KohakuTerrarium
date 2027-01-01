"""``group_status`` — read snapshot of caller's group."""

import asyncio
from typing import Any

import kohakuterrarium.terrarium.tools.hooks as group_hooks
from kohakuterrarium.builtins.tool_catalog import register_builtin
from kohakuterrarium.modules.tool.base import ToolResult
from kohakuterrarium.terrarium.child_model import own_selector
from kohakuterrarium.terrarium.graph.part import join_parts
from kohakuterrarium.terrarium.multi_node.group.joined import (
    joined_context,
    planned_size,
)
from kohakuterrarium.terrarium.spawn.budget import (
    Room,
    may_spawn,
    room_below,
)
from kohakuterrarium.terrarium.tools.across import host_link, whole_group
from kohakuterrarium.terrarium.tools.base import GroupTool
from kohakuterrarium.terrarium.tools.common import serialize_channel_history
from kohakuterrarium.terrarium.tools.context import (
    GroupContext,
    engine_is_in_cluster,
    waiting_messages,
)
from kohakuterrarium.terrarium.tools.permission import readable_channels
from kohakuterrarium.terrarium.tools.status_text import render_group_status
from kohakuterrarium.utils.deferred import deferred

usable_models = deferred("kohakuterrarium.llm.presets.usable:usable_models")
models_sections = deferred(
    "kohakuterrarium.terrarium.tools.models_text:models_sections"
)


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
                "models": {
                    "type": "string",
                    "description": "List what llm of group_add_node takes: all, or "
                    "words of a name",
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

        group = await whole_group(gctx)
        whole = join_parts(group.parts)
        readable = readable_channels(gctx)
        for entry in whole["channels"] if include_history else ():
            name = entry["name"]
            ch = registry.get(name) if registry is not None else None
            if ch is not None and name in readable:
                entry["history"] = serialize_channel_history(ch, history_limit)
                entry["history_total"] = len(getattr(ch, "history", []) or [])

        result: dict[str, Any] = {
            "graph_id": graph.graph_id,
            "self": {
                "creature_id": gctx.caller.creature_id,
                "name": gctx.caller.name,
                "is_privileged": gctx.caller.is_privileged,
            },
            **whole,
            "machines": group.parts,
            "unseen": group.unseen,
            "in_cluster": engine_is_in_cluster(engine),
            "team": _room_of_whole(gctx, group.parts),
            "max_creatures": planned_size(group.parts),
            "outside": group_hooks.outside_names(engine),
            "waiting": waiting_messages(engine, gctx.caller.creature_id),
        }

        if include_spawnable:
            result["spawnable"] = _list_spawnable_for_caller(gctx)
            link = host_link(gctx)
            result["spawn_on"] = await link.machines(gctx.caller) if link else []
        if words := str(args.get("models") or "").strip():
            result["models"] = await _models_for(gctx, words)

        return ToolResult(output=render_group_status(result), exit_code=0)


def _room_of_whole(gctx: GroupContext, parts: list[dict[str, Any]]) -> Room:
    """How full the caller's team is, with its creatures on other machines."""
    whole = joined_context(parts, gctx.caller.creature_id) if len(parts) > 1 else None
    whole = whole or gctx
    return room_below(whole.engine, whole.caller)


async def _models_for(gctx: GroupContext, words: str) -> list[str]:
    """The sections on the models that the caller may name for a child."""
    link = host_link(gctx) if engine_is_in_cluster(gctx.engine) else None
    here, elsewhere = await asyncio.gather(
        asyncio.to_thread(usable_models),
        link.models(gctx.caller) if link else _nowhere(),
    )
    words = "all" if words.lower() == "true" else words
    own = own_selector(gctx.caller.agent)
    return models_sections(here, elsewhere, words, own)


async def _nowhere() -> dict[str, Any]:
    return {}


def _list_spawnable_for_caller(gctx: GroupContext) -> list[dict[str, Any]]:
    workspace = group_hooks.resolve_workspace(gctx.engine, gctx.caller)
    return group_hooks.list_spawnable(workspace)
