"""``group_wire`` — direct output-wire add/remove."""

from typing import Any

from kohakuterrarium.builtins.tool_catalog import register_builtin
from kohakuterrarium.modules.tool.base import ToolResult
from kohakuterrarium.terrarium.creature.naming import find_called, graph_members
from kohakuterrarium.terrarium.tools.base import GroupTool
from kohakuterrarium.terrarium.tools.common import err, ok, resolve_target_or_error
from kohakuterrarium.terrarium.tools.context import GroupContext
from kohakuterrarium.terrarium.tools.permission import (
    add_wire_refusal,
    remove_wire_refusal,
)


@register_builtin("group_wire")
class GroupWireTool(GroupTool):
    across = True
    changes_nothing = True

    @property
    def tool_name(self) -> str:
        return "group_wire"

    @property
    def description(self) -> str:
        return (
            "Add or remove an output wire: a creature's turn-end text goes to another. "
            "Use it to build pipelines. Not for channels - use group_channel."
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["add", "remove"]},
                "to": {"type": "string"},
                "from": {"type": "string", "description": "Default you"},
                "with_content": {
                    "type": "boolean",
                    "description": "Default true; false only notifies",
                },
                "prompt": {
                    "type": "string",
                    "description": "Template around the text",
                },
                "prompt_format": {
                    "type": "string",
                    "enum": ["simple", "jinja"],
                },
                "allow_self_trigger": {"type": "boolean"},
                "edge_id": {"type": "string"},
            },
            "required": ["action"],
        }

    async def _run(self, gctx: GroupContext, args: dict[str, Any]) -> ToolResult:
        action = (args.get("action") or "").strip()
        from_id = (args.get("from") or "").strip() or gctx.caller.creature_id
        from_creature, target_error = resolve_target_or_error(gctx, from_id)
        if target_error is not None:
            return target_error

        if action == "add":
            to_id = (args.get("to") or "").strip()
            if not to_id:
                return err("'to' is required for action='add'")
            to_creature, target_error = resolve_target_or_error(gctx, to_id)
            if target_error is not None:
                return target_error
            refusal = add_wire_refusal(
                gctx, from_creature, to_creature
            ) or gctx.changes.out_of_reach([from_creature])
            if refusal:
                return err(refusal)
            target: dict[str, Any] = {
                "to": to_creature.creature_id,
                "with_content": bool(args.get("with_content", True)),
            }
            if args.get("prompt"):
                target["prompt"] = args["prompt"]
            if args.get("prompt_format"):
                target["prompt_format"] = args["prompt_format"]
            if args.get("allow_self_trigger") is not None:
                target["allow_self_trigger"] = bool(args["allow_self_trigger"])
            try:
                done = await gctx.changes.wire_output(from_creature.creature_id, target)
            except Exception as exc:
                return err(f"wire_output failed: {exc}")
            return ok(
                {
                    **done,
                    "from": from_creature.creature_id,
                    "to": to_creature.creature_id,
                    "caller_graph_id": gctx.caller.graph_id,
                }
            )

        if action == "remove":
            edge_id = (args.get("edge_id") or "").strip()
            if not edge_id:
                return err("'edge_id' is required for action='remove'")
            refusal = remove_wire_refusal(
                gctx, from_creature, _wire_target(gctx, from_creature, edge_id)
            ) or gctx.changes.out_of_reach([from_creature])
            if refusal:
                return err(refusal)
            try:
                done = await gctx.changes.unwire_output(
                    from_creature.creature_id, edge_id
                )
            except Exception as exc:
                return err(f"unwire_output failed: {exc}")
            return ok(
                {
                    **done,
                    "edge_id": edge_id,
                    "from": from_creature.creature_id,
                    "caller_graph_id": gctx.caller.graph_id,
                }
            )

        return err(f"unknown action {action!r}")


def _wire_target(gctx: GroupContext, source: Any, edge_id: str) -> str:
    """The id of the creature that ``source``'s wire ``edge_id`` goes to."""
    for edge in gctx.changes.output_wires(source.creature_id):
        if edge.get("id") == edge_id:
            named = str(edge.get("to") or "")
            members = graph_members(gctx.engine, gctx.graph.graph_id)
            found = find_called(members, named)
            return found.creature_id if found is not None else named
    return ""
