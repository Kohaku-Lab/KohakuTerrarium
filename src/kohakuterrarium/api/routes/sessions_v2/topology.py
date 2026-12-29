"""Expose session channel and graph-topology operations."""

from typing import Any, Literal

from fastapi import Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import ChannelRenameError, ConfigError, error_text
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.managers.keeper import AccountManagers, managers_of
from kohakuterrarium.api.routes.sessions_v2._helpers import (
    resolve_connect_target_id,
    resolve_creature_id,
)
from kohakuterrarium.api.schemas import (
    ChannelAdd,
    ChannelSend,
    ChannelUpdate,
    WireChannel,
)
from kohakuterrarium.studio.manage import calling
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions import topology as topology_lib
from kohakuterrarium.studio.sessions.cluster import order as order_lib
from kohakuterrarium.terrarium.multi_node.channels.reading import channel_named
from kohakuterrarium.terrarium.multi_node.cluster import session_scope
from kohakuterrarium.terrarium.multi_node.routing import graph_there
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class ConnectPayload(BaseModel):
    """Describe a directed channel connection between two creatures."""

    sender: str
    receiver: str
    channel: str | None = None
    channel_type: str = "queue"


class RenameChannelPayload(BaseModel):
    """The new name of a live shared channel."""

    name: str


class OrderPayload(BaseModel):
    """The ids of creatures and the names of channels as they are to stand in the lists."""

    creatures: list[str] | None = None
    channels: list[str] | None = None


class DisconnectPayload(BaseModel):
    sender: str
    receiver: str
    channel: str | None = None


@router.post("/{a_session_id}/merge/{b_session_id}")
async def merge_sessions(
    a_session_id: str,
    b_session_id: str,
    channel: str | None = None,
    creature: str | None = None,
    direction: Literal["send", "listen"] | None = None,
    service: TerrariumService = Depends(get_service),
):
    """Make one session of two.

    ``creature`` is one of session b that is to ``send`` or ``listen`` on
    ``channel`` of session a: only it is wired, and only that way. It may be in
    session a already. Without it a creature of each session is connected.

    An explicit ``channel`` reuses an existing channel instead of creating a
    parallel auto-named bridge. Graphs of one machine become one; those of two
    machines are linked.
    """
    if not a_session_id or not b_session_id:
        raise HTTPException(400, "both session ids are required")
    if creature is not None:
        if not channel or direction is None:
            raise HTTPException(400, "a creature needs a channel and a direction")
        return await _join_by_channel(
            service, a_session_id, b_session_id, creature, channel, direction
        )
    if a_session_id == b_session_id:
        return {"session_id": a_session_id, "merged": False}
    a_graph = await service.get_graph(a_session_id)
    if a_graph is None:
        raise HTTPException(404, f"session {a_session_id!r} not found")
    b_graph = await service.get_graph(b_session_id)
    if b_graph is None:
        raise HTTPException(404, f"session {b_session_id!r} not found")
    if not a_graph.creature_ids or not b_graph.creature_ids:
        raise HTTPException(400, "cannot merge a session with no creatures")
    a_cid = next(iter(a_graph.creature_ids))
    b_cid = next(iter(b_graph.creature_ids))
    try:
        result = await service.connect(a_cid, b_cid, channel=channel, into=a_cid)
    except (KeyError, ValueError) as e:
        raise HTTPException(400, error_text(e))
    keep_gid = getattr(result, "graph_id", None) or a_session_id
    waits = topology_lib.waits_to_be_heard(service, keep_gid, result.channel)
    return {"session_id": keep_gid, "merged": True, **waits}


async def _join_by_channel(
    service: TerrariumService,
    session_id: str,
    other_id: str,
    creature: str,
    channel: str,
    direction: str,
) -> dict[str, Any]:
    if await graph_there(service, session_id) is None:
        raise HTTPException(404, f"session {session_id!r} not found")
    cid = await resolve_creature_id(service, creature, other_id, by_id=True)
    apart = other_id not in session_scope(service, session_id)
    try:
        await topology_lib.wire_creature(
            service, session_id, cid, channel, direction, join=True
        )
    except (KeyError, ValueError) as e:
        raise HTTPException(400, error_text(e))
    waits = topology_lib.waits_to_be_heard(service, session_id, channel)
    return {"session_id": session_id, "merged": apart, **waits}


@router.get("/{session_id}/channels")
async def list_session_channels(
    session_id: str, service: TerrariumService = Depends(get_service)
):
    """List a session's shared channels.

    Check graph existence first because the service-wide lookup returns an empty
    result for both an unknown session and a session without channels.
    """
    if await graph_there(service, session_id) is None:
        raise HTTPException(404, f"session {session_id!r} not found")
    try:
        return await topology_lib.list_channels(service, session_id)
    except KeyError as e:
        raise HTTPException(404, error_text(e))


@router.post("/{session_id}/channels")
async def add_session_channel(
    session_id: str,
    req: ChannelAdd,
    service: TerrariumService = Depends(get_service),
):
    """Declare a shared channel in a local or worker-hosted session."""
    try:
        info = await topology_lib.add_channel(
            service,
            session_id,
            req.name,
            channel_type=req.channel_type,
            description=req.description,
        )
        return {"status": "created", "channel": info}
    except (KeyError, ValueError) as e:
        raise HTTPException(400, error_text(e))


@router.get("/{session_id}/channels/{channel}")
async def get_session_channel(
    session_id: str,
    channel: str,
    service: TerrariumService = Depends(get_service),
):
    """Return one shared channel or distinguish missing sessions and channels."""
    if await graph_there(service, session_id) is None:
        raise HTTPException(404, f"session {session_id!r} not found")
    try:
        info = await topology_lib.channel_info(service, session_id, channel)
    except KeyError as e:
        raise HTTPException(404, error_text(e))
    if info is None:
        raise HTTPException(404, f"Channel not found: {channel}")
    return info


@router.get("/{session_id}/order")
async def get_session_order(
    session_id: str, service: TerrariumService = Depends(get_service)
):
    """The order the user gave the lists of a session; who is not named stands behind."""
    try:
        return (await lifecycle.get_session_async(service, session_id)).order
    except KeyError as e:
        raise HTTPException(404, error_text(e))


@router.put("/{session_id}/order")
async def set_session_order(
    session_id: str,
    req: OrderPayload,
    service: TerrariumService = Depends(get_service),
):
    """Arrange the creatures or the channels in the lists of a session, for every window."""
    try:
        await order_lib.set_order(
            service, session_id, req.model_dump(exclude_none=True)
        )
        return (await lifecycle.get_session_async(service, session_id)).order
    except KeyError as e:
        raise HTTPException(404, error_text(e))


@router.post("/{session_id}/channels/{channel}/rename")
async def rename_session_channel(
    session_id: str,
    channel: str,
    req: RenameChannelPayload,
    service: TerrariumService = Depends(get_service),
):
    """Rename a shared channel of a running session, on every machine that has it."""
    if await graph_there(service, session_id) is None:
        raise HTTPException(404, f"session {session_id!r} not found")
    if await channel_named(service, session_id, channel) is None:
        raise HTTPException(404, f"channel {channel!r} not found")
    name = req.name.strip()
    if not name or len(name) > 64 or ":" in name:
        raise HTTPException(400, "Channel name must contain 1–64 characters and no ':'")
    try:
        return await topology_lib.rename_channel(service, session_id, channel, name)
    except ChannelRenameError as exc:
        return JSONResponse(status_code=409, content=exc.payload())


@router.patch("/{session_id}/channels/{channel}")
async def update_session_channel(
    session_id: str,
    channel: str,
    req: ChannelUpdate,
    service: TerrariumService = Depends(get_service),
):
    """Change a shared channel's description, close or open it, or change when its
    messages are read; of ``attention`` only the fields named."""
    if await graph_there(service, session_id) is None:
        raise HTTPException(404, f"session {session_id!r} not found")
    try:
        return await topology_lib.update_channel(
            service,
            session_id,
            channel,
            description=req.description,
            closed=req.closed,
            attention=req.attention,
        )
    except KeyError as e:
        raise HTTPException(404, error_text(e))
    except ConfigError as e:
        raise HTTPException(400, str(e))


@router.delete("/{session_id}/channels/{channel}")
async def remove_session_channel(
    session_id: str,
    channel: str,
    service: TerrariumService = Depends(get_service),
):
    """Remove a shared channel, unwiring every member; the graph may split."""
    if await graph_there(service, session_id) is None:
        raise HTTPException(404, f"session {session_id!r} not found")
    try:
        return await topology_lib.remove_channel(service, session_id, channel)
    except KeyError as e:
        raise HTTPException(404, error_text(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/{session_id}/channels/{channel}/send")
async def send_session_channel(
    session_id: str,
    channel: str,
    req: ChannelSend,
    service: TerrariumService = Depends(get_service),
    managers: list[AccountManagers] = Depends(managers_of),
):
    """Send a message to a channel of the session, wherever it runs.

    ``reply_to`` is the id of the message this one answers. A Gems or Symbiont of the
    account that it names or answers is called.
    ``held_for`` names machines that are away and get the message when they are
    back, ``not_delivered_to`` those that will not get it.
    """
    content: str | list[dict] = (
        req.content
        if isinstance(req.content, str)
        else [part.model_dump() for part in req.content]
    )
    try:
        sent = await calling.send(
            service,
            managers,
            session_id,
            channel,
            content,
            req.sender,
            reply_to=req.reply_to,
            message_id=req.message_id,
        )
        return {**sent.to_dict(), "status": "sent"}
    except KeyError as e:
        raise HTTPException(404, error_text(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/{session_id}/connect")
async def connect_creatures(
    session_id: str,
    req: ConnectPayload,
    service: TerrariumService = Depends(get_service),
):
    """Connect two creatures through a channel, merging graphs when possible.

    Cross-node connections replicate the channel and establish a broadcast
    subscription between sites.
    """
    # The URL session is authoritative: resolve both endpoints in that exact
    # session or logical cluster before allowing the topology mutation.
    try:
        sender_id = await resolve_creature_id(
            service, req.sender, session_id, by_id=True
        )
        receiver_id = await resolve_connect_target_id(service, req.receiver, session_id)
        return await topology_lib.connect(
            service,
            sender_id,
            receiver_id,
            channel=req.channel,
            channel_type=req.channel_type,
            into=receiver_id,
        )
    except (KeyError, ValueError) as e:
        raise HTTPException(400, error_text(e))


@router.post("/{session_id}/disconnect")
async def disconnect_creatures(
    session_id: str,
    req: DisconnectPayload,
    service: TerrariumService = Depends(get_service),
):
    """Disconnect two creatures and remove any cross-node subscription."""
    try:
        sender_id = await resolve_creature_id(
            service, req.sender, session_id, by_id=True
        )
        receiver_id = await resolve_creature_id(
            service, req.receiver, session_id, by_id=True
        )
        return await topology_lib.disconnect(
            service, sender_id, receiver_id, channel=req.channel
        )
    except (KeyError, ValueError) as e:
        raise HTTPException(400, error_text(e))


@router.post("/{session_id}/creatures/{creature_id}/wire")
async def wire_session_creature(
    session_id: str,
    creature_id: str,
    req: WireChannel,
    service: TerrariumService = Depends(get_service),
):
    """Add a creature's listen or send edge on an existing channel."""
    # The topology helper emits the change event; emitting here would duplicate it.
    try:
        cid = await resolve_creature_id(service, creature_id, session_id, by_id=True)
        await topology_lib.wire_creature(
            service, session_id, cid, req.channel, req.direction, enabled=True
        )
        waits = topology_lib.waits_to_be_heard(service, session_id, req.channel)
        return {"status": "wired", **waits}
    except (KeyError, ValueError) as e:
        raise HTTPException(400, error_text(e))


@router.delete("/{session_id}/creatures/{creature_id}/wire")
async def unwire_session_creature(
    session_id: str,
    creature_id: str,
    req: WireChannel,
    service: TerrariumService = Depends(get_service),
):
    """Remove a listen / send edge for a creature on an existing channel."""
    try:
        cid = await resolve_creature_id(service, creature_id, session_id, by_id=True)
        await topology_lib.wire_creature(
            service,
            session_id,
            cid,
            req.channel,
            req.direction,
            enabled=False,
        )
        return {"status": "unwired"}
    except (KeyError, ValueError) as e:
        raise HTTPException(400, error_text(e))
