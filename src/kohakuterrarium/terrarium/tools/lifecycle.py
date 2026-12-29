"""Remove members of the caller's team, and start, stop, pause, resume or kill them."""

from typing import Any

import kohakuterrarium.terrarium.graph.topology as _topo
from kohakuterrarium.builtins.tool_catalog import register_builtin
from kohakuterrarium.modules.tool.base import ToolResult
from kohakuterrarium.terrarium.graph.ownership import children_of, descendants
from kohakuterrarium.terrarium.tools.across import later_text
from kohakuterrarium.terrarium.tools.base import MemberTool
from kohakuterrarium.terrarium.tools.changes import HOLDS, SESSION_STOPS
from kohakuterrarium.terrarium.tools.common import err, ok
from kohakuterrarium.terrarium.tools.context import GroupContext
from kohakuterrarium.terrarium.tools.permission import split_refusal

COPIES_STAY = (
    "What it changed there is not all in the project. Merge the branch, or give the "
    "folder up with `git worktree remove --force <folder>`."
)


@register_builtin("group_remove_node")
class GroupRemoveNodeTool(MemberTool):
    across = True
    verb = "remove"

    @property
    def tool_name(self) -> str:
        return "group_remove_node"

    @property
    def description(self) -> str:
        return (
            "Remove a member of your team for good. Use it when nobody needs it any "
            "more. Not for stopping one for now - use group_control_node."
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
        graph, cid = gctx.graph, target.creature_id
        creatures = gctx.engine._creatures
        subtree = bool(args.get("subtree", False))
        below = descendants(graph, cid) if subtree else []
        for member in map(creatures.__getitem__, below):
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
        heir = creatures.get(graph.parent_links.get(cid, ""))
        handed = [] if subtree else children_of(graph, cid)
        done = await gctx.changes.remove(cid, subtree=subtree)
        result: dict[str, Any] = {"removed": going if subtree else cid}
        if later := later_text(done.get("waiting", ())):
            result["later"] = later
        if copies := done.get("copies"):
            result["copies_that_stay"] = copies
            result["note"] = COPIES_STAY
        if handed:
            result["handed_over"] = handed
            result["to"] = heir.name if heir is not None else None
        return ok(result)


#: What ``group_control_node`` does to a member.
ACTIONS = ("pause", "resume", "stop", "start", "kill")


@register_builtin("group_control_node")
class GroupControlNodeTool(MemberTool):
    across = True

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
        verb = self.verb_of(args)
        done = await gctx.changes.control(target.creature_id, verb)
        if later := later_text(done.pop("waiting", ()), HOLDS.get(verb, "")):
            done["later"] = later
        if noted := done.get("taken_back"):
            done["note"] = (
                f"It is not {(HOLDS | SESSION_STOPS)[noted]}: its machine is away and had not done it."
            )
        return ok(done)
