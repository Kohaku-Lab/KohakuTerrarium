"""Remove, start, stop, pause, resume and kill members of the caller's team."""

from typing import Any

import kohakuterrarium.terrarium.graph.topology as _topo
from kohakuterrarium.builtins.tool_catalog import register_builtin
from kohakuterrarium.modules.tool.base import ToolResult
from kohakuterrarium.terrarium.graph.ownership import children_of, descendants
from kohakuterrarium.terrarium.tools.base import MemberTool
from kohakuterrarium.terrarium.tools.common import err, ok
from kohakuterrarium.terrarium.tools.context import GroupContext
from kohakuterrarium.terrarium.tools.permission import split_refusal


@register_builtin("group_remove_node")
class GroupRemoveNodeTool(MemberTool):
    verb = "remove"

    @property
    def tool_name(self) -> str:
        return "group_remove_node"

    @property
    def description(self) -> str:
        return (
            "Remove a member of your team. Use it when its work is finished. Not for "
            "stopping one for now - use group_stop_node."
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "creature_id": {"type": "string"},
                "subtree": {
                    "type": "boolean",
                    "description": "Also remove every creature below it",
                },
            },
            "required": ["creature_id"],
        }

    async def _act(
        self, gctx: GroupContext, target: Any, args: dict[str, Any]
    ) -> ToolResult:
        engine, graph, cid = gctx.engine, gctx.graph, target.creature_id
        subtree = bool(args.get("subtree", False))
        below = descendants(graph, cid) if subtree else []
        for member in map(engine.get_creature, below):
            if member.is_privileged:
                return err(
                    f"`{member.name}` below it is privileged; only the user can "
                    "remove it."
                )
        going = [*reversed(below), cid]

        def change(state: _topo.TopologyState) -> _topo.TopologyDelta:
            deltas = [_topo.remove_creature(state, gone) for gone in going]
            return next((d for d in deltas if d.kind == "split"), deltas[-1])

        refusal = split_refusal(gctx, change, f"Removing `{target.name}`")
        if refusal:
            return err(refusal)
        heir = engine._creatures.get(graph.parent_links.get(cid, ""))
        handed = [] if subtree else children_of(graph, cid)
        await engine.remove_creature(cid, subtree=subtree)
        result: dict[str, Any] = {"removed": going if subtree else cid}
        if handed:
            result["handed_over"] = handed
            result["to"] = heir.name if heir is not None else None
        return ok(result)


@register_builtin("group_start_node")
class GroupStartNodeTool(MemberTool):
    verb = "start"

    @property
    def tool_name(self) -> str:
        return "group_start_node"

    @property
    def description(self) -> str:
        return "Start a stopped member of your team. Use it to put it back to work."

    async def _act(
        self, gctx: GroupContext, target: Any, args: dict[str, Any]
    ) -> ToolResult:
        if target.is_running:
            return err(f"creature {target.name!r} is already running")
        await gctx.engine.start(target.creature_id)
        return ok({"started": target.creature_id})


@register_builtin("group_stop_node")
class GroupStopNodeTool(MemberTool):
    verb = "stop"

    @property
    def tool_name(self) -> str:
        return "group_stop_node"

    @property
    def description(self) -> str:
        return (
            "Stop a member of your team and keep it. Use it to end its work for now; "
            "group_start_node brings it back."
        )

    async def _act(
        self, gctx: GroupContext, target: Any, args: dict[str, Any]
    ) -> ToolResult:
        if not target.is_running:
            return err(f"creature {target.name!r} is not running")
        await gctx.engine.stop(target.creature_id)
        return ok({"stopped": target.creature_id})


@register_builtin("group_pause_node")
class GroupPauseNodeTool(MemberTool):
    verb = "pause"

    @property
    def tool_name(self) -> str:
        return "group_pause_node"

    @property
    def description(self) -> str:
        return (
            "Hold a member of your team: messages queue, no new turns. Use it for a "
            "short wait."
        )

    async def _act(
        self, gctx: GroupContext, target: Any, args: dict[str, Any]
    ) -> ToolResult:
        if not target.is_running:
            return err(f"creature {target.name!r} is not running")
        if target.paused:
            return err(f"creature {target.name!r} is already paused")
        target.pause()
        return ok({"paused": target.creature_id})


@register_builtin("group_resume_node")
class GroupResumeNodeTool(MemberTool):
    verb = "resume"

    @property
    def tool_name(self) -> str:
        return "group_resume_node"

    @property
    def description(self) -> str:
        return (
            "Resume a paused member of your team. Use it to let it take turns again, "
            "queued messages first."
        )

    async def _act(
        self, gctx: GroupContext, target: Any, args: dict[str, Any]
    ) -> ToolResult:
        if not target.paused:
            return err(f"creature {target.name!r} is not paused")
        target.resume()
        return ok({"resumed": target.creature_id})


@register_builtin("group_kill_node")
class GroupKillNodeTool(MemberTool):
    verb = "kill"

    @property
    def tool_name(self) -> str:
        return "group_kill_node"

    @property
    def description(self) -> str:
        return (
            "Stop a stuck member of your team and mark it killed. Use it when it hangs."
        )

    async def _act(
        self, gctx: GroupContext, target: Any, args: dict[str, Any]
    ) -> ToolResult:
        if not target.is_running:
            return err(f"creature {target.name!r} is not running")
        await gctx.engine.stop(target.creature_id)
        target._killed = True
        return ok({"killed": target.creature_id, "hard_kill_supported": False})
