"""``group_add_node`` — spawn a creature below the caller."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import kohakuterrarium.terrarium.tools.hooks as group_hooks
from kohakuterrarium.builtins.tool_catalog import register_builtin
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.recovery.missing_folder import missing_folder
from kohakuterrarium.errors import EndedMeanwhileError
from kohakuterrarium.modules.tool.base import ToolContext, ToolResult
from kohakuterrarium.packages.resolve import is_package_ref
from kohakuterrarium.session.unread_mail import until_kept
from kohakuterrarium.terrarium.attention.earlier import will_join
from kohakuterrarium.terrarium.child_model import (
    caller_model,
    model_payload,
    resolve_spawn_model,
    spawn_config,
    spawn_llm_args,
)
from kohakuterrarium.terrarium.events import EngineEvent, EventKind
from kohakuterrarium.terrarium.spawn.answer import SPAWN_KIND
from kohakuterrarium.terrarium.spawn.budget import (
    room_below,
    spawn_limit,
    spawn_refusal,
)
from kohakuterrarium.terrarium.tools.across import host_link, link_of
from kohakuterrarium.terrarium.tools.base import GroupTool
from kohakuterrarium.terrarium.tools.channel import wire_member
from kohakuterrarium.terrarium.tools.common import err, missing_channel_error, ok
from kohakuterrarium.terrarium.tools.context import (
    GroupContext,
    GroupToolError,
    engine_is_in_cluster,
)
from kohakuterrarium.terrarium.tools.deliver import deliver_direct, explained
from kohakuterrarium.terrarium.tools.inherit import (
    child_working_dir,
    child_workspace_refusal,
    inherited_settings,
)
from kohakuterrarium.terrarium.tools.permission import join_refusal
from kohakuterrarium.terrarium.tools.spawn_elsewhere import SpawnAsked, spawn_elsewhere


@register_builtin("group_add_node")
class GroupAddNodeTool(GroupTool):
    #: Whether the schema offers ``machine``: only where a host connects machines.
    names_machines = True

    @property
    def tool_name(self) -> str:
        return "group_add_node"

    @property
    def description(self) -> str:
        return (
            "Spawn a creature that works beside you, with an optional first task. Use "
            "it to share out work too large for one, or work that goes on."
        )

    def get_parameters_schema(self) -> dict:
        properties = {
            "config_path": {
                "type": "string",
                "description": "Creature config path or @pkg/creatures/<name>",
            },
            "name": {"type": "string"},
            "task": {"type": "string", "description": "Sent once it runs"},
            "channels": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Existing channels to put it on, with those whose "
                "work touches its own",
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
        }
        if self.names_machines:
            properties["machine"] = {
                "type": "string",
                "description": "Run it on this one; group_status lists them",
            }
        return {
            "type": "object",
            "properties": properties,
            "required": ["config_path"],
        }

    def touches(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> list[tuple[str, Any]]:
        ref = str(args.get("config_path") or args.get("config_ref") or "").strip()
        return [("read", ref)] if ref and not is_package_ref(ref) else []

    async def _run(self, gctx: GroupContext, args: dict[str, Any]) -> ToolResult:
        try:
            asked = _read_args(args)
        except ValueError as exc:
            return err(str(exc))
        link = host_link(gctx)
        if not asked.machine or (link is not None and asked.machine == link.machine):
            return await _spawn_here(gctx, asked)
        if link is None:
            return err(
                f"machine {asked.machine!r} cannot be used: KohakuTerrarium is not "
                "connected to other machines here"
            )
        return await spawn_elsewhere(gctx, asked, link)


def _read_args(args: dict[str, Any]) -> SpawnAsked:
    """The arguments; raises ``ValueError`` with what is wrong with them."""
    # ``config_ref`` is the argument's name in calls to ``group_spawn_child``.
    ref = str(args.get("config_path") or args.get("config_ref") or "").strip()
    if not ref:
        raise ValueError("config_path is required")
    limit = args.get("spawn_limit")
    try:
        limit = None if limit in (None, "") else int(limit)
    except (TypeError, ValueError):
        limit = -1
    if limit is not None and limit < 0:
        raise ValueError("spawn_limit must be a whole number from 0")
    return SpawnAsked(
        config_path=ref,
        name=(args.get("name") or "").strip(),
        task=(args.get("task") or "").strip(),
        channels=list(dict.fromkeys(args.get("channels") or [])),
        spawn_limit=limit,
        llm=args.get("llm"),
        pwd=args.get("pwd") or "",
        machine=str(args.get("machine") or "").strip(),
    )


async def _spawn_here(gctx: GroupContext, asked: SpawnAsked) -> ToolResult:
    """Start the creature on this machine."""
    pwd = child_working_dir(_caller_pwd(gctx), asked.pwd) or _caller_pwd(gctx)
    async with _place(gctx, asked) as place:
        if "refused" in place:
            return err(place["refused"])
        refusal = child_workspace_refusal(gctx.caller.agent, pwd)
        if refusal:
            return err(f"cannot spawn a creature in {pwd!r}: {refusal}")
        return await _started_here(gctx, asked, pwd, place)


@asynccontextmanager
async def _place(
    gctx: GroupContext, asked: SpawnAsked
) -> AsyncIterator[dict[str, Any]]:
    """The host's answer that the caller may have the child, held while it starts.

    ``refused`` says why not. Empty when this machine decides alone: it has no
    others beside it, or the host cannot be asked.
    """
    link = host_link(gctx) if engine_is_in_cluster(gctx.engine) else None
    held = None
    if link is not None:
        try:
            name = asked.name or load_agent_config(asked.config_path).name
        except Exception as exc:
            yield {"refused": _failed(asked, exc)}
            return
        held = await link.reserve(gctx.caller, name, asked.channels)
    place = held or {}
    if not held and (refusal := _refusal(gctx, asked)):
        place = {"refused": refusal}
    try:
        yield place
    finally:
        if held and "ticket" in held:
            await link.release(held["ticket"])


def _refusal(gctx: GroupContext, asked: SpawnAsked) -> str:
    """Why the caller may not have the child, as far as this machine knows."""
    refusal = spawn_refusal(gctx.engine, gctx.caller)
    for channel in asked.channels:
        if refusal:
            break
        if channel not in gctx.graph.channels:
            return missing_channel_error(gctx.graph, channel).error
        refusal = join_refusal(gctx, (), channel)
    return refusal


def _failed(asked: SpawnAsked, exc: Exception) -> str:
    unknown = isinstance(exc, FileNotFoundError)
    hint = ". group_status lists what you can spawn" if unknown else ""
    return f"failed to spawn creature from {asked.config_path!r}: {exc}{hint}"


async def _started_here(
    gctx: GroupContext, asked: SpawnAsked, pwd: str, place: dict[str, Any]
) -> ToolResult:
    """:func:`_start_here`, which ends when its session is stopped or deleted."""
    try:
        return await gctx.engine.arrivals.run(_start_here(gctx, asked, pwd, place))
    except EndedMeanwhileError as exc:
        return err(_failed(asked, exc))


async def _start_here(
    gctx: GroupContext, asked: SpawnAsked, pwd: str, place: dict[str, Any]
) -> ToolResult:
    """Build, start and wire the creature, and give it its task.

    When the call is cut off before the task is given, the creature is removed.
    """
    caller, ref = gctx.caller, asked.config_path
    graph_id = caller.graph_id

    def admit() -> None:
        if caller.graph_id != graph_id or caller.creature_id not in gctx.engine:
            raise GroupToolError("your group changed; try again")
        late = "" if place else spawn_refusal(gctx.engine, caller)
        if late:
            raise GroupToolError(late)

    try:
        model = caller_model(caller.agent)
        loaded = load_agent_config(ref)
        choice = resolve_spawn_model(
            loaded,
            asked.llm,
            model.name,
            child_models=caller.agent.config.child_models,
        )
        child = await gctx.engine.add_creature(
            spawn_config(ref, loaded, choice),
            graph=graph_id,
            pwd=pwd,
            name=asked.name or None,
            is_privileged=False,
            parent_creature_id=caller.creature_id,
            spawn_limit=asked.spawn_limit,
            io="hosted",
            # Started once it runs under its parent's plugin policies.
            start=False,
            settings=lambda built: inherited_settings(caller.agent, built.agent, pwd),
            _admit=admit,
            _look=place.get("look", ""),
            **spawn_llm_args(choice, model.selector, model.live),
        )
    except GroupToolError as exc:
        return err(str(exc))
    except Exception as exc:
        return err(_failed(asked, exc))
    if model.live is not None and child.agent.llm is caller.agent.llm:
        child.agent.share_llm()

    try:
        failure = await _set_to_work(gctx, child, asked, across=bool(place))
    except asyncio.CancelledError:
        await _remove_shielded(gctx, child)
        raise
    if failure:
        return err(failure)
    await gctx.engine.checkpoint_graph(child.graph_id)
    limit = spawn_limit(child)
    return ok(
        {
            "creature_id": child.creature_id,
            "name": child.name,
            "graph_id": child.graph_id,
            "parent_creature_id": child.parent_creature_id,
            "spawn_limit": "unlimited" if limit is None else limit,
            "team_size": place.get("team_size")
            or room_below(gctx.engine, caller).in_words,
            "task_delivered": bool(asked.task),
            "channels": asked.channels,
            **({"folder": gone} if (gone := missing_folder(pwd)) else {}),
            **model_payload(choice),
        }
    )


async def _set_to_work(
    gctx: GroupContext, child: Any, asked: SpawnAsked, *, across: bool
) -> str:
    """Start and wire the added ``child`` and give it its task; why not, or empty."""
    caller = gctx.caller
    await group_hooks.attach_session_store(
        gctx.engine, child, config_path=asked.config_path, config_type="agent"
    )
    undone = await _settle_then_start(gctx, child)
    if undone:
        return undone
    gctx.engine._emit(
        EngineEvent(
            kind=EventKind.PARENT_LINK_CHANGED,
            creature_id=child.creature_id,
            graph_id=child.graph_id,
            payload={"parent": caller.creature_id, "change": "added"},
        )
    )
    for channel in asked.channels:
        will_join(child, channel, task_follows=bool(asked.task))
        failure = await _wire(gctx, child, channel, across=across)
        if failure:
            return (
                f"spawned {child.name!r} ({child.creature_id}) but could not wire "
                f"it to {channel!r}; no task was delivered: {failure}"
            )
    if asked.task:
        task = explained(caller, asked.task, to=child)
        deliver_direct(caller, child, task, SPAWN_KIND)
        await until_kept(child.agent)
    return ""


async def _remove_shielded(gctx: GroupContext, child: Any) -> None:
    """Remove a new creature, also when the call is cut off once more."""
    if child.creature_id not in gctx.engine:
        return
    removal = asyncio.create_task(gctx.engine.remove_creature(child, split=False))
    try:
        await asyncio.shield(removal)
    except asyncio.CancelledError:
        await removal
        raise


async def _wire(gctx: GroupContext, child: Any, channel: str, *, across: bool) -> str:
    """Put the child on a channel; why it failed, or empty.

    ``across`` has the host do it: the channel may be on another machine.
    """
    link = link_of(gctx) if across else None
    if link is not None:
        args = {"action": "wire", "channel": channel, "direction": "both"}
        args["creature_id"] = child.creature_id
        done = await link.act(gctx.caller, "group_channel", args)
        if done is not None:
            return done.error or ""
    for direction in ("send", "listen"):
        wired = await wire_member(gctx, child, channel, direction)
        if wired.error:
            return wired.error
    return ""


def _caller_pwd(gctx: GroupContext) -> str:
    executor = getattr(gctx.caller.agent, "executor", None)
    return str(getattr(executor, "_working_dir", None) or "")


async def _settle_then_start(gctx: GroupContext, child: Any) -> str:
    """Give the unstarted ``child`` its parent's plugin policies, then start it.

    On failure the child is removed. Returns an error message, empty when
    the child took every policy and is running.
    """
    try:
        await gctx.engine.settle(child)
        await gctx.engine.start(child)
    except Exception as exc:
        await _remove_shielded(gctx, child)
        return (
            f"spawned {child.name!r} could not take its parent's plugin "
            f"policies and was removed: {exc}"
        )
    return ""
