"""Remove members of the caller's team, and start, stop, pause, resume or kill them."""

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
            "stopping one for now - use group_control_node."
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


#: What ``group_control_node`` does to a member.
ACTIONS = ("pause", "resume", "stop", "start", "kill")


@register_builtin("group_control_node")
class GroupControlNodeTool(MemberTool):
    @property
    def tool_name(self) -> str:
        return "group_control_node"

    @property
    def description(self) -> str:
        return (
            "Start, stop, pause, resume or kill a member of your team. Use it to hold "
            "one back for now, to end its work and keep it, or to bring it back."
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "creature_id": {"type": "string"},
                "action": {
                    "type": "string",
                    "enum": list(ACTIONS),
                    "description": (
                        "pause: messages queue, no new turns, until resume. stop: "
                        "cancels its work, until start. kill: stop for one that hangs"
                    ),
                },
            },
            "required": ["creature_id", "action"],
        }

    def verb_of(self, args: dict[str, Any]) -> str:
        return str(args.get("action") or "").strip().lower()

    async def _run(self, gctx: GroupContext, args: dict[str, Any]) -> ToolResult:
        if self.verb_of(args) not in ACTIONS:
            return err(
                f"action must be one of {', '.join(ACTIONS)}, got "
                f"{args.get('action')!r}"
            )
        return await super()._run(gctx, args)

    async def _act(
        self, gctx: GroupContext, target: Any, args: dict[str, Any]
    ) -> ToolResult:
        action, cid = self.verb_of(args), target.creature_id
        if action in ("pause", "stop", "kill") and not target.is_running:
            return err(f"creature {target.name!r} is not running")
        match action:
            case "start":
                if target.is_running:
                    return err(f"creature {target.name!r} is already running")
                await gctx.engine.start(cid)
                return ok({"started": cid})
            case "stop":
                await gctx.engine.stop(cid)
                return ok({"stopped": cid})
            case "pause":
                if target.paused:
                    return err(f"creature {target.name!r} is already paused")
                target.pause()
                return ok({"paused": cid})
            case "resume":
                if not target.paused:
                    return err(f"creature {target.name!r} is not paused")
                target.resume()
                return ok({"resumed": cid})
        await gctx.engine.stop(cid)
        target._killed = True
        return ok({"killed": cid, "hard_kill_supported": False})
