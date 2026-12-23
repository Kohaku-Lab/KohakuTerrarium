"""Connect a client's websocket to a creature, wherever the creature runs."""

from functools import partial
from typing import Any

from fastapi import WebSocket

from kohakuterrarium.studio.attach.bridge import bridge_stream
from kohakuterrarium.studio.attach.held_inputs import ChatPlace
from kohakuterrarium.studio.attach.inputs import TypedInputs
from kohakuterrarium.studio.attach.io_cluster import attach_io_cluster
from kohakuterrarium.studio.attach.session_creature import find_session_creature
from kohakuterrarium.studio.sessions.cluster.fold import cluster_groups
from kohakuterrarium.terrarium import TerrariumService
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.limited import typing_as


async def attach_io(
    websocket: WebSocket,
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    *,
    authority: CommandAuthority = CommandAuthority(),
) -> None:
    """Serve one client of ``creature_id`` until it leaves.

    Typed commands run with ``authority``; no client frame can change it. A
    session spread over several nodes gets one stream per node. Raises
    ``KeyError`` when the session has no such creature.
    """
    for primary, members in cluster_groups(service).items():
        if session_id != primary and session_id not in members:
            continue
        try:
            await attach_io_cluster(websocket, service, primary, creature_id, authority)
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
        await bridge_stream(
            websocket, stream, show=show, take=partial(inputs.send, stream, place)
        )
    finally:
        inputs.close()


__all__ = ["attach_io"]
