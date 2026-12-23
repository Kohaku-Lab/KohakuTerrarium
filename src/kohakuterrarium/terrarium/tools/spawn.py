"""``group_add_node`` — spawn a creature below the caller."""

from typing import Any

import kohakuterrarium.terrarium.tools.hooks as group_hooks
from kohakuterrarium.builtins.tool_catalog import register_builtin
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.llm.profiles.resolve import resolve_controller_llm
from kohakuterrarium.modules.tool.base import ToolResult
from kohakuterrarium.terrarium.child_model import (
    model_payload,
    resolve_spawn_model,
    spawn_config,
    spawn_llm_args,
)
from kohakuterrarium.terrarium.events import EngineEvent, EventKind
from kohakuterrarium.terrarium.spawn.budget import (
    room_below,
    spawn_limit,
    spawn_refusal,
)
from kohakuterrarium.terrarium.tools.base import GroupTool
from kohakuterrarium.terrarium.tools.channel import wire_member
from kohakuterrarium.terrarium.tools.common import err, missing_channel_error, ok
from kohakuterrarium.terrarium.tools.context import GroupContext, GroupToolError
from kohakuterrarium.terrarium.tools.deliver import deliver_direct
from kohakuterrarium.terrarium.tools.inherit import (
    child_working_dir,
    child_workspace_refusal,
    inherit_plugin_options,
)
from kohakuterrarium.terrarium.tools.permission import join_refusal


@register_builtin("group_add_node")
class GroupAddNodeTool(GroupTool):
    @property
    def tool_name(self) -> str:
        return "group_add_node"

    @property
    def description(self) -> str:
        return (
            "Spawn a creature into your group, with an optional first task. Use it "
            "when work needs its own inbox and session."
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "config_path": {
                    "type": "string",
                    "description": "Creature config path or @pkg/creatures/<name>",
                },
                "name": {"type": "string"},
                "task": {"type": "string", "description": "Sent once it runs"},
                "channels": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Existing channels it listens and sends on",
                },
                "spawn_limit": {
                    "type": "integer",
                    "description": "Creatures it may have below it; 0 for none",
                },
                "llm": {
                    "type": "string",
                    "description": "Default: the config's model, else yours",
                },
                "pwd": {"type": "string"},
            },
            "required": ["config_path"],
        }

    async def _run(self, gctx: GroupContext, args: dict[str, Any]) -> ToolResult:
        # ``config_ref`` is the argument's name in calls to ``group_spawn_child``.
        ref = str(args.get("config_path") or args.get("config_ref") or "").strip()
        if not ref:
            return err("config_path is required")
        asked = args.get("spawn_limit")
        try:
            asked = None if asked in (None, "") else int(asked)
        except (TypeError, ValueError):
            asked = -1
        if asked is not None and asked < 0:
            return err("spawn_limit must be a whole number from 0")
        caller = gctx.caller
        refusal = spawn_refusal(gctx.engine, caller)
        if refusal:
            return err(refusal)
        channels = list(dict.fromkeys(args.get("channels") or []))
        for channel in channels:
            if channel not in gctx.graph.channels:
                return missing_channel_error(gctx.graph, channel)
            refusal = join_refusal(gctx, (), channel)
            if refusal:
                return err(refusal)
        pwd = child_working_dir(_caller_pwd(gctx), args.get("pwd") or "")
        pwd = pwd or _caller_pwd(gctx)
        refusal = child_workspace_refusal(caller.agent, pwd)
        if refusal:
            return err(f"cannot spawn a creature in {pwd!r}: {refusal}")

        graph_id = caller.graph_id

        def admit() -> None:
            if caller.graph_id != graph_id or caller.creature_id not in gctx.engine:
                raise GroupToolError("your group changed; try again")
            late = spawn_refusal(gctx.engine, caller)
            if late:
                raise GroupToolError(late)

        try:
            model = _caller_llm(gctx)
            loaded = load_agent_config(ref)
            choice = resolve_spawn_model(
                loaded,
                args.get("llm"),
                model,
                child_models=caller.agent.config.child_models,
            )
            child = await gctx.engine.add_creature(
                spawn_config(ref, loaded, choice),
                graph=graph_id,
                pwd=pwd,
                name=(args.get("name") or "").strip() or None,
                is_privileged=False,
                parent_creature_id=caller.creature_id,
                spawn_limit=asked,
                io="none",
                # Started once it runs under its parent's plugin policies.
                start=False,
                _admit=admit,
                **spawn_llm_args(choice, model),
            )
        except GroupToolError as exc:
            return err(str(exc))
        except Exception as exc:
            return err(f"failed to spawn creature from {ref!r}: {exc}")

        await group_hooks.attach_session_store(
            gctx.engine, child, config_path=ref, config_type="agent"
        )
        undone = await _inherit_then_start(gctx, child, pwd)
        if undone:
            return err(undone)
        gctx.engine._emit(
            EngineEvent(
                kind=EventKind.PARENT_LINK_CHANGED,
                creature_id=child.creature_id,
                graph_id=child.graph_id,
                payload={"parent": caller.creature_id, "change": "added"},
            )
        )
        for channel in channels:
            for direction in ("send", "listen"):
                wired = await wire_member(gctx, child, channel, direction)
                if wired.error:
                    return err(
                        f"spawned {child.name!r} ({child.creature_id}) but could "
                        f"not wire it to {channel!r}; no task was delivered: "
                        f"{wired.error}"
                    )
        task = (args.get("task") or "").strip()
        if task:
            deliver_direct(caller, child, task, "group_add_node")
        await gctx.engine.checkpoint_graph(child.graph_id)
        room, limit = room_below(gctx.engine, caller), spawn_limit(child)
        return ok(
            {
                "creature_id": child.creature_id,
                "name": child.name,
                "graph_id": child.graph_id,
                "parent_creature_id": child.parent_creature_id,
                "spawn_limit": "unlimited" if limit is None else limit,
                "team_size": (
                    room.used if room.limit is None else f"{room.used} of {room.limit}"
                ),
                "task_delivered": bool(task),
                "channels": channels,
                **model_payload(choice),
            }
        )


def _caller_pwd(gctx: GroupContext) -> str:
    executor = getattr(gctx.caller.agent, "executor", None)
    return str(getattr(executor, "_working_dir", None) or "")


def _caller_llm(gctx: GroupContext) -> str | None:
    """Return the caller's model selector, or None when it names no profile."""
    get_ident = getattr(gctx.caller.agent, "llm_identifier", None)
    identifier = get_ident() if callable(get_ident) else ""
    if not identifier or resolve_controller_llm({}, llm=identifier) is None:
        return None
    return identifier


async def _inherit_then_start(gctx: GroupContext, child: Any, pwd: str) -> str:
    """Give the unstarted ``child`` its parent's plugin policies, then start it.

    On failure the child is removed. Returns an error message, empty when
    the child took every policy and is running.
    """
    try:
        await inherit_plugin_options(gctx.caller.agent, child.agent, pwd)
        await gctx.engine.start(child)
    except Exception as exc:
        await gctx.engine.remove_creature(child, split=False)
        return (
            f"spawned {child.name!r} could not take its parent's plugin "
            f"policies and was removed: {exc}"
        )
    return ""
