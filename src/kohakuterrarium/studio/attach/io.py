"""Connect a client's websocket to a creature, wherever the creature runs."""

import asyncio
from functools import partial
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
from kohakuterrarium.studio.attach.session_creature import find_session_creature
from kohakuterrarium.studio.sessions.cluster.fold import cluster_groups
from kohakuterrarium.terrarium import TerrariumService
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.multi_node.channels import cluster_members_for
from kohakuterrarium.terrarium.service.limited import typing_as

# How often a connection looks whether its session has the same parts.
_LOOK_SECONDS = 0.5
TEAM_CHANGED = "team changed"


async def attach_io(
    websocket: WebSocket,
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    *,
    authority: CommandAuthority = CommandAuthority(),
    attached: Attached = nobody_waits,
) -> None:
    """Serve one client of ``creature_id`` until it leaves.

    ``attached`` is awaited when nothing the creature does can be missed any more,
    before the client's first frame. Typed commands run with ``authority``; no
    client frame can change it. A session spread over several nodes gets one stream
    per node. When a part on another node joins or leaves, the websocket is closed
    with ``TEAM_CHANGED``, and the client connects again to what is there. Raises
    ``KeyError`` when the session has no such creature.
    """
    parts = _parts(service, session_id)
    is_attached = False

    async def told() -> None:
        nonlocal is_attached
        await attached()
        is_attached = True

    serving = asyncio.create_task(
        _serve(websocket, service, session_id, creature_id, authority, told)
    )
    watching = asyncio.create_task(_until_changed(service, session_id, parts))
    try:
        await asyncio.wait({serving, watching}, return_when=asyncio.FIRST_COMPLETED)
        if serving.done():
            await serving
            return
        serving.cancel()
        await asyncio.wait({serving})
        if not is_attached:
            await attached()
        await websocket.close(NODE_LOST_CLOSE_CODE, TEAM_CHANGED)
    finally:
        watching.cancel()
        serving.cancel()
        await asyncio.wait({serving, watching})


def _parts(service: "TerrariumService", session_id: str) -> set[tuple[str, str]]:
    """The nodes and graphs of a session; empty for one on a single node."""
    return set(cluster_members_for(service, session_id))


async def _until_changed(
    service: "TerrariumService", session_id: str, parts: set[tuple[str, str]]
) -> None:
    """Return once the session has other parts than ``parts`` and they are settled."""
    before = parts
    while True:
        await asyncio.sleep(_LOOK_SECONDS)
        now = _parts(service, session_id)
        if now == before and now != parts:
            return
        before = now


async def _serve(
    websocket: WebSocket,
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    authority: CommandAuthority,
    attached: Attached,
) -> None:
    """Pass frames both ways between the client and the parts of the session."""
    for primary, members in cluster_groups(service).items():
        if session_id != primary and session_id not in members:
            continue
        try:
            await attach_io_cluster(
                websocket, service, primary, creature_id, authority, attached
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

    async def show(frame: dict[str, Any]) -> dict[str, Any] | None:
        return None if inputs.came(frame) else frame

    try:
        async with stream:
            await attached()
            await bridge_stream(
                websocket, stream, show=show, take=partial(inputs.send, stream, place)
            )
    finally:
        inputs.close()


__all__ = ["TEAM_CHANGED", "attach_io"]
