"""``group_add_node`` — spawn a creature below the caller."""

import asyncio
from typing import Any

import kohakuterrarium.terrarium.tools.hooks as group_hooks
from kohakuterrarium.builtins.tool_catalog import register_builtin
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.core.recovery.missing_folder import missing_folder
from kohakuterrarium.errors import EndedMeanwhileError, KTError
from kohakuterrarium.modules.tool.base import ToolContext, ToolResult
from kohakuterrarium.packages.resolve import is_package_ref
from kohakuterrarium.session.unread_mail import until_kept
from kohakuterrarium.terrarium.attention.earlier import will_join
from kohakuterrarium.terrarium.child_model import (
    caller_model,
    model_payload,
    own_selector,
    resolve_spawn_model,
    spawn_config,
    spawn_llm_args,
    spawn_model_refusal,
)
from kohakuterrarium.terrarium.events import EngineEvent, EventKind
from kohakuterrarium.terrarium.spawn.answer import SPAWN_KIND
from kohakuterrarium.terrarium.spawn.budget import (
    room_below,
    spawn_limit,
    spawn_refusal,
)
from kohakuterrarium.terrarium.tools.across import host_link
from kohakuterrarium.terrarium.tools.base import GroupTool
from kohakuterrarium.terrarium.tools.common import err, ok
from kohakuterrarium.terrarium.tools.context import (
    GroupContext,
    GroupToolError,
)
from kohakuterrarium.terrarium.tools.deliver import deliver_direct, explained
from kohakuterrarium.terrarium.tools.inherit import (
    child_working_dir,
    child_workspace_refusal,
    inherited_settings,
)
from kohakuterrarium.terrarium.tools.spawn.at_place import place_refusal
from kohakuterrarium.terrarium.tools.spawn.bud import bud_here
from kohakuterrarium.terrarium.tools.spawn.elsewhere import SpawnAsked, spawn_elsewhere
from kohakuterrarium.terrarium.tools.spawn.place import (
    failed,
    place_for,
    remove_new,
    wire_to,
)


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
            "Spawn a creature that stays and works beside you. Use it for work that "
            "goes on or splits up, or views that should meet. Not for one answer - use "
            "a sub-agent."
        )

    def get_parameters_schema(self) -> dict:
        properties = {
            "config_path": {
                "type": "string",
                "description": "Such as @kt-biome/creatures/general; "
                "group_status lists them",
            },
            "bud_of": {
                "type": "string",
                "description": "Instead of config_path: a creature, you too, to copy "
                "with its whole conversation",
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
                "description": "provider/model@option=value; group_status with models "
                "lists them. Default: the config's model, else yours",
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
        if asked.bud_of:
            return await bud_here(gctx, asked)
        link = host_link(gctx)
        if hands := hands_of(gctx.caller.agent):
            if refused := _away(asked, hands):
                return err(refused)
        if not asked.machine or (link is not None and asked.machine == link.machine):
            return await _spawn_here(gctx, asked)
        if link is None:
            return err(
                f"machine {asked.machine!r} cannot be used: KohakuTerrarium is not "
                "connected to other machines here"
            )
        return await spawn_elsewhere(gctx, asked, link)


def _away(asked: SpawnAsked, hands: Any) -> str:
    """Why a creature that works on another computer may not start this one; its
    children work where it does."""
    if asked.machine:
        return (
            f"your children work where you do, on {hands.place.label}; leave `machine` "
            "out"
        )
    if not is_package_ref(asked.config_path):
        return (
            "a creature config is read on the computer KT runs on, and you work on "
            f"{hands.place.label}: name one of a package, such as "
            "@kt-biome/creatures/general, or use bud_of"
        )
    return ""


def _read_args(args: dict[str, Any]) -> SpawnAsked:
    """The arguments; raises ``ValueError`` with what is wrong with them."""
    # ``config_ref`` is the argument's name in calls to ``group_spawn_child``.
    ref = str(args.get("config_path") or args.get("config_ref") or "").strip()
    bud_of = str(args.get("bud_of") or "").strip()
    if bool(ref) == bool(bud_of):
        raise ValueError("pass either config_path or bud_of")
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
        llm=str(args.get("llm") or "").strip(),
        pwd=args.get("pwd") or "",
        machine=str(args.get("machine") or "").strip(),
        bud_of=bud_of,
    )


async def _spawn_here(gctx: GroupContext, asked: SpawnAsked) -> ToolResult:
    """Start the creature on this machine."""
    if asked.llm:
        if refused := await asyncio.to_thread(spawn_model_refusal, asked.llm):
            return err(refused)
    hands = hands_of(gctx.caller.agent)
    given = "" if hands is not None else asked.pwd
    pwd = child_working_dir(_caller_pwd(gctx), given) or _caller_pwd(gctx)
    async with place_for(gctx, asked) as place:
        if "refused" in place:
            return err(place["refused"])
        refusal = child_workspace_refusal(gctx.caller.agent, pwd)
        if refusal:
            folder = pwd if hands is None else hands.folder
            return err(f"cannot spawn a creature in {folder!r}: {refusal}")
        try:
            works_at = await _place_of_child(hands, asked.pwd)
        except (KTError, OSError) as exc:
            return err(f"cannot spawn a creature in {asked.pwd!r}: {exc}")
        return await _started_here(gctx, asked, pwd, place, works_at)


async def _place_of_child(hands: Any, folder: str) -> dict[str, Any]:
    """Where the child of a creature that works elsewhere works: at the same place, in
    ``folder`` there if one is named."""
    if hands is None:
        return {}
    place = hands.place
    if folder:
        place = place.at(await hands.resolved(folder))
    return {"works_at": place.written, "package_tools_here": hands.packages_too}


async def _started_here(
    gctx: GroupContext,
    asked: SpawnAsked,
    pwd: str,
    place: dict[str, Any],
    works_at: dict[str, Any],
) -> ToolResult:
    """:func:`_start_here`, which ends when its session is stopped or deleted."""
    try:
        return await gctx.engine.arrivals.run(
            _start_here(gctx, asked, pwd, place, works_at)
        )
    except EndedMeanwhileError as exc:
        return err(failed(asked, exc))


async def _start_here(
    gctx: GroupContext,
    asked: SpawnAsked,
    pwd: str,
    place: dict[str, Any],
    works_at: dict[str, Any],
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
        if not works_at:
            if refused := await asyncio.to_thread(place_refusal, gctx, loaded):
                return err(f"cannot spawn a creature from {ref!r}: {refused}")
            # What was looked at is what holds, whatever the file says by now.
            works_at = {"works_at": loaded.works_at}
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
            **works_at,
            **spawn_llm_args(choice, model.selector, model.live),
        )
    except GroupToolError as exc:
        return err(str(exc))
    except Exception as exc:
        return err(failed(asked, exc))
    if model.live is not None and child.agent.llm is caller.agent.llm:
        child.agent.share_llm()

    try:
        failure = await _set_to_work(gctx, child, asked, across=bool(place))
    except asyncio.CancelledError:
        await remove_new(gctx, child)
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
            **model_payload(choice, own_selector(child.agent)),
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
        failure = await wire_to(gctx, child, channel, across=across)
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
        await remove_new(gctx, child)
        return (
            f"spawned {child.name!r} could not take its parent's plugin "
            f"policies and was removed: {exc}"
        )
    return ""
