"""Connect a client's websocket to a creature, wherever the creature runs."""

import asyncio
from typing import Any

from fastapi import WebSocket

from kohakuterrarium.studio.attach.bridge import NODE_LOST_CLOSE_CODE, bridge_stream
from kohakuterrarium.studio.attach.held_inputs import ChatPlace
from kohakuterrarium.studio.attach.inputs import TypedInputs
from kohakuterrarium.studio.attach.io_cluster import (
    Attached,
    attach_io_cluster,
    nobody_waits,
)
from kohakuterrarium.studio.attach.parts import SessionParts, TeamChangedError
from kohakuterrarium.studio.attach.session_creature import find_session_creature
from kohakuterrarium.studio.sessions.cluster.fold import cluster_groups
from kohakuterrarium.terrarium import TerrariumService
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.multi_node.clocks import clock_ahead, goes_on_here
from kohakuterrarium.terrarium.service.limited import typing_as

TEAM_CHANGED = "team changed"


async def attach_io(
    websocket: WebSocket,
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    *,
    authority: CommandAuthority = CommandAuthority(),
    attached: Attached = nobody_waits,
    groups: bool = False,
) -> None:
    """Serve one client of ``creature_id`` until it leaves.

    ``attached`` is awaited when nothing the creature does can be missed any more,
    before the client's first frame. Typed commands run with ``authority``; no
    client frame can change it. A session spread over several nodes gets one stream
    per node. When a part on another node joins or leaves, the websocket is closed
    with ``TEAM_CHANGED``, and the client connects again to what is there. ``groups``:
    the client takes several frames in one message. Raises ``KeyError`` when the session
    has no such creature.
    """
    parts = SessionParts(service, session_id)
    is_attached = False

    async def told() -> None:
        nonlocal is_attached
        await attached()
        is_attached = True

    serving = asyncio.create_task(
        _serve(
            websocket,
            service,
            session_id,
            creature_id,
            authority,
            told,
            parts,
            groups,
        )
    )
    watching = asyncio.create_task(parts.until_changed())
    try:
        await asyncio.wait({serving, watching}, return_when=asyncio.FIRST_COMPLETED)
        if serving.done():
            try:
                await serving
                return
            except TeamChangedError:
                pass
        serving.cancel()
        await asyncio.wait({serving})
        if not is_attached:
            await attached()
        await websocket.close(NODE_LOST_CLOSE_CODE, TEAM_CHANGED)
    finally:
        watching.cancel()
        serving.cancel()
        await asyncio.wait({serving, watching})


async def _serve(
    websocket: WebSocket,
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    authority: CommandAuthority,
    attached: Attached,
    parts: SessionParts,
    groups: bool,
) -> None:
    """Pass frames both ways between the client and the parts of the session."""
    for primary, members in cluster_groups(service).items():
        if session_id != primary and session_id not in members:
            continue
        try:
            await attach_io_cluster(
                websocket,
                service,
                primary,
                creature_id,
                authority,
                attached,
                parts,
                groups,
            )
            return
        except KeyError:
            # A stale view of the cluster degrades to the creature's own graph.
            break
    info = await find_session_creature(service, session_id, creature_id)
    if info is None:
        raise KeyError(creature_id)
    place = ChatPlace(session_id, info.creature_id, creature_id)
    with typing_as(authority):
        stream = await service.node_stream(
            "attach.chat", place.to_args(authority), creature=info.creature_id
        )
    inputs = TypedInputs(service, authority, websocket.send_json)

    async def take(frame: dict[str, Any]) -> None:
        parts.check(frame)
        await inputs.send(stream, place, frame)

    async def show(frame: dict[str, Any]) -> dict[str, Any] | None:
        if inputs.came(frame):
            return None
        return goes_on_here(frame, clock_ahead(service, stream.node))

    try:
        async with stream:
            await attached()
            await bridge_stream(websocket, stream, show=show, take=take, groups=groups)
    finally:
        inputs.close()


__all__ = ["TEAM_CHANGED", "attach_io"]
