"""``group_add_node`` with ``bud_of``: a child that begins as a copy of a creature."""

import asyncio
from pathlib import PurePosixPath
from typing import Any

from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.errors import EndedMeanwhileError, KTError
from kohakuterrarium.modules.tool.base import ToolResult
from kohakuterrarium.session.unread_mail import until_kept
from kohakuterrarium.terrarium.attention.earlier import will_join
from kohakuterrarium.terrarium.budding.asked import SAME, BudAsked
from kohakuterrarium.terrarium.budding.bud import bud, folder_of
from kohakuterrarium.terrarium.spawn.answer import SPAWN_KIND
from kohakuterrarium.terrarium.spawn.budget import (
    room_below,
    spawn_limit,
    spawn_refusal,
)
from kohakuterrarium.terrarium.tools.across import host_link
from kohakuterrarium.terrarium.tools.common import err, ok
from kohakuterrarium.terrarium.tools.context import (
    GroupContext,
    GroupToolError,
    resolve_group_target,
)
from kohakuterrarium.terrarium.tools.deliver import deliver_direct, explained
from kohakuterrarium.terrarium.tools.inherit import child_working_dir
from kohakuterrarium.terrarium.tools.permission import bud_refusal
from kohakuterrarium.terrarium.tools.spawn.elsewhere import SpawnAsked
from kohakuterrarium.terrarium.tools.spawn.place import (
    failed,
    place_for,
    remove_new,
    wire_to,
)


async def bud_here(gctx: GroupContext, asked: SpawnAsked) -> ToolResult:
    """Make the bud, a child of the caller, and give it its task."""
    try:
        original = resolve_group_target(gctx, asked.bud_of)
    except GroupToolError as exc:
        return err(f"{exc}. Only a creature on your own machine can become two.")
    if refusal := bud_refusal(gctx, original) or _contradicts(gctx, original, asked):
        return err(refusal)
    async with place_for(gctx, asked) as place:
        if "refused" in place:
            return err(place["refused"])
        try:
            return await gctx.engine.arrivals.run(_bud(gctx, original, asked, place))
        except (GroupToolError, KTError, EndedMeanwhileError) as exc:
            return err(failed(asked, exc))


def _contradicts(gctx: GroupContext, original: Any, asked: SpawnAsked) -> str:
    """Why what was passed beside ``bud_of`` does not go with it, or empty."""
    if asked.llm:
        return (
            "A bud goes on with the model of the creature it comes from; leave out llm."
        )
    link = host_link(gctx)
    if asked.machine and (link is None or asked.machine != link.machine):
        return "A bud starts on the machine of the creature it comes from."
    if asked.pwd and (hands := hands_of(original.agent)) is not None:
        at = PurePosixPath(hands.folder)
        if at / asked.pwd != at:
            return (
                f"A bud works in the same folder of {hands.place.label}; leave out pwd."
            )
        return ""
    folder = folder_of(original)
    if asked.pwd and child_working_dir(folder, asked.pwd) != child_working_dir(
        "", folder
    ):
        return (
            "A bud works in a copy of the Git project of its own, or in the same folder "
            f"when pwd is {folder!r}."
        )
    return ""


async def _bud(
    gctx: GroupContext, original: Any, asked: SpawnAsked, place: dict[str, Any]
) -> ToolResult:
    caller, engine = gctx.caller, gctx.engine
    graph_id = caller.graph_id

    def admit() -> None:
        if caller.graph_id != graph_id or caller.creature_id not in engine:
            raise GroupToolError("your group changed; try again")
        if late := "" if place else spawn_refusal(engine, caller):
            raise GroupToolError(late)

    how = BudAsked(name=asked.name, folder=SAME if asked.pwd else "")
    child = await bud(
        engine,
        original,
        how,
        parent=caller,
        spawn_limit=asked.spawn_limit,
        _admit=admit,
        _look=place.get("look", ""),
    )
    try:
        for channel in asked.channels:
            if channel in child.listen_channels and channel in child.send_channels:
                continue
            will_join(child, channel, task_follows=bool(asked.task))
            if wrong := await wire_to(gctx, child, channel, across=bool(place)):
                return err(
                    f"made {child.name!r} ({child.creature_id}) but could not wire it to "
                    f"{channel!r}; no task was delivered: {wrong}"
                )
        if asked.task:
            task = explained(caller, asked.task, to=child)
            deliver_direct(caller, child, task, SPAWN_KIND)
            await until_kept(child.agent)
    except asyncio.CancelledError:
        await remove_new(gctx, child)
        raise
    await engine.checkpoint_graph(child.graph_id)
    limit, own = spawn_limit(child), child.descent.own
    return ok(
        {
            "creature_id": child.creature_id,
            "name": child.name,
            "bud_of": original.name,
            "graph_id": child.graph_id,
            "parent_creature_id": child.parent_creature_id,
            "spawn_limit": "unlimited" if limit is None else limit,
            "team_size": place.get("team_size") or room_below(engine, caller).in_words,
            "task_delivered": bool(asked.task),
            "channels": child.listen_channels,
            "pwd": folder_of(child),
            **({"branch": own.branch} if own is not None else {}),
        }
    )


__all__ = ["bud_here"]
