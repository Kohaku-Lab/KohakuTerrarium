"""What every way to start a creature below the caller needs: its place and its channels."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.terrarium.spawn.budget import room_below, spawn_refusal
from kohakuterrarium.terrarium.spawn.planned import grown_past_plan
from kohakuterrarium.terrarium.tools.across import host_link, link_of
from kohakuterrarium.terrarium.tools.channel import wire_member
from kohakuterrarium.terrarium.tools.common import missing_channel_error
from kohakuterrarium.terrarium.tools.context import (
    GroupContext,
    engine_is_in_cluster,
)
from kohakuterrarium.terrarium.tools.permission import join_refusal
from kohakuterrarium.terrarium.tools.spawn.elsewhere import SpawnAsked


@asynccontextmanager
async def place_for(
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
            name = (
                asked.name or asked.bud_of or load_agent_config(asked.config_path).name
            )
        except Exception as exc:
            yield {"refused": failed(asked, exc)}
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


def sizes(gctx: GroupContext, place: dict[str, Any]) -> dict[str, str]:
    """How large the caller's team is with the new creature, and the group once it has
    more than planned; ``place`` is what :func:`place_for` gave."""
    if place:
        return {
            "team_size": place["team_size"],
            "group_size": place.get("group_size", ""),
        }
    return {
        "team_size": room_below(gctx.engine, gctx.caller).in_words,
        "group_size": grown_past_plan(gctx.engine.get_graph(gctx.caller.graph_id)),
    }


def failed(asked: SpawnAsked, exc: Exception) -> str:
    """What the caller reads of a creature that could not be started."""
    unknown = isinstance(exc, FileNotFoundError)
    hint = ". group_status lists what you can spawn" if unknown else ""
    return f"failed to spawn creature from {asked.bud_of or asked.config_path!r}: {exc}{hint}"


async def remove_new(gctx: GroupContext, child: Any) -> None:
    """Remove a new creature, also when the call is cut off once more."""
    if child.creature_id not in gctx.engine:
        return
    removal = asyncio.create_task(gctx.engine.remove_creature(child, split=False))
    try:
        await asyncio.shield(removal)
    except asyncio.CancelledError:
        await removal
        raise


async def wire_to(gctx: GroupContext, child: Any, channel: str, *, across: bool) -> str:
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


__all__ = ["failed", "place_for", "remove_new", "sizes", "wire_to"]
