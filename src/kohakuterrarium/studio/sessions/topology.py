"""Manage session channels, connections, and per-creature wiring.

Channels belong to session graphs and are always broadcast. Connecting or
disconnecting creatures may merge or split graphs; the engine owns that
topology bookkeeping. Channel variants in :mod:`core.channel` are private to
sub-agent communication.
"""

from collections.abc import Mapping
from typing import Any

from kohakuterrarium.studio.sessions.handles import channel_row
from kohakuterrarium.terrarium import TerrariumService
from kohakuterrarium.terrarium.multi_node.channels.hearing import not_heard_yet
from kohakuterrarium.terrarium.multi_node.channels.reading import channel_named
from kohakuterrarium.terrarium.service.dto import SentToChannel
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


async def add_channel(
    service: "TerrariumService",
    session_id: str,
    name: str,
    *,
    channel_type: str = "broadcast",
    description: str = "",
) -> dict[str, Any]:
    """Declare a channel in a session.

    Routes through the service Protocol so multi-node deployments
    reach the graph's home node.  Unwrapping to the local engine
    here silently 404s for remote-hosted graphs.

    ``channel_type`` is accepted for legacy HTTP payload compatibility;
    graph channels are always broadcast at the Terrarium layer.
    """
    _ = channel_type
    info = await service.add_channel(session_id, name, description=description)
    return channel_row(info)


async def update_channel(
    service: "TerrariumService",
    session_id: str,
    name: str,
    *,
    description: str | None = None,
    closed: bool | None = None,
    attention: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Change what is given of a channel; None keeps the rest."""
    info = await service.update_channel(
        session_id, name, description=description, closed=closed, attention=attention
    )
    return channel_row(info)


async def rename_channel(
    service: "TerrariumService", session_id: str, old: str, new: str
) -> dict[str, str]:
    """Rename a live channel through its owning service."""
    return {"name": await service.rename_channel(session_id, old, new)}


async def remove_channel(
    service: "TerrariumService",
    session_id: str,
    name: str,
) -> dict[str, Any]:
    """Remove a channel through the service and return its topology delta."""
    delta = await service.remove_channel(session_id, name)
    return {
        "removed": name,
        "delta": {
            "kind": getattr(delta, "kind", "nothing"),
            "old_graph_ids": list(getattr(delta, "old_graph_ids", []) or []),
            "new_graph_ids": list(getattr(delta, "new_graph_ids", []) or []),
            "affected": sorted(getattr(delta, "affected_creatures", []) or []),
        },
    }


async def list_channels(
    service: "TerrariumService", session_id: str
) -> list[dict[str, Any]]:
    """List shared channels through the service that owns the session graph."""
    channels = await service.list_channels(session_id)
    return [channel_row(channel) for channel in channels]


async def channel_info(
    service: "TerrariumService", session_id: str, channel: str
) -> dict[str, Any] | None:
    """Get info about a specific channel in a session, including history.

    Service-routed for the same reason as :func:`list_channels`.  The
    response includes a ``history`` list of recorded messages on the
    channel — the frontend uses this as the source of truth for the
    cross-creature broadcast log (see journey bug #134 — the chat WS
    only attaches AFTER messages were sent, so the WS replay alone
    misses them).  When the channel object exists but has no recorded
    history yet (or the service can't reach it — defensive), ``history``
    is an empty list rather than absent so the JSON shape stays stable.
    """
    target = await channel_named(service, session_id, channel)
    if target is None:
        return None
    # History is optional service data; preserve a stable empty-list response
    # when the owning backend cannot provide it.
    history: list[dict[str, Any]] = []
    try:
        history = await service.channel_history(session_id, channel)
    except KeyError:
        history = []
    except Exception:  # pragma: no cover - defensive
        logger.warning(
            "channel_history failed",
            session_id=session_id,
            channel=channel,
            exc_info=True,
        )
        history = []
    return {**channel_row(target), "history": history}


async def send_to_channel(
    service: "TerrariumService",
    session_id: str,
    channel: str,
    content: str | list[dict],
    sender: str = "human",
    *,
    message_id: str = "",
    reply_to: str | None = None,
    sender_id: str | None = None,
    outside: Mapping[str, str] | None = None,
) -> SentToChannel:
    """Send a message to a session channel; the answer names the machines without it.

    ``sender_id`` and ``outside`` are those of the service.
    """
    return await service.send_channel_message(
        session_id,
        channel,
        content,
        sender=sender,
        message_id=message_id,
        reply_to=reply_to,
        sender_id=sender_id,
        outside=outside,
    )


async def connect(
    service: "TerrariumService",
    sender: str,
    receiver: str,
    *,
    channel: str | None = None,
    channel_type: str = "broadcast",
    into: str | None = None,
) -> dict[str, Any]:
    """Wire ``sender → receiver`` via a channel.  Returns the
    ``ConnectionResult`` as a dict.

    Routes through the service Protocol so cross-node connect
    actually fires the ``MultiNodeTerrariumService.connect`` cross-
    site path (channel replicated on both nodes + terrarium.broadcast
    cross-subscription).  Unwrapping to the local engine here makes
    cross-cluster wiring silently impossible from the graph editor.

    ``channel_type`` is accepted for legacy HTTP payload compatibility;
    graph channels are always broadcast at the Terrarium layer.
    ``into`` is the one whose session the other joins.
    """
    _ = channel_type
    result = await service.connect(sender, receiver, channel=channel, into=into)
    return _connection_result_to_dict(result)


async def disconnect(
    service: "TerrariumService",
    sender: str,
    receiver: str,
    *,
    channel: str | None = None,
) -> dict[str, Any]:
    """Drop the ``sender → receiver`` link.  Returns the
    ``DisconnectionResult`` as a dict.

    Service-routed: handles cross-node creatures by undoing the
    forwarder subscription on top of per-side wire removal.
    """
    result = await service.disconnect(sender, receiver, channel=channel)
    return _disconnection_result_to_dict(result)


async def wire_creature(
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    channel: str,
    direction: str,
    *,
    enabled: bool = True,
    join: bool = False,
) -> None:
    """Toggle a listen / send edge for a creature on an existing channel.

    ``direction`` is ``"listen"`` or ``"send"``.  When ``creature_id``
    is the literal ``"root"`` the call resolves to the session's
    privileged creature (if any).  Updates topology edges and injects /
    removes the channel trigger as needed.  ``join`` first makes the session of a
    creature from elsewhere part of this one.

    Routes via ``service.wire_creature`` so multi-node deployments
    reach the creature's home node instead of always touching the
    host's local engine.
    """
    await service.wire_creature(
        session_id, creature_id, channel, direction, enabled=enabled, join=join
    )


def _connection_result_to_dict(result: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"channel": getattr(result, "channel", "")}
    delta = getattr(result, "delta", None)
    if delta is not None:
        out["delta"] = {
            "kind": getattr(delta, "kind", "nothing"),
            "old_graph_ids": list(getattr(delta, "old_graph_ids", []) or []),
            "new_graph_ids": list(getattr(delta, "new_graph_ids", []) or []),
            "affected": sorted(getattr(delta, "affected_creatures", []) or []),
        }
    elif hasattr(result, "delta_kind"):
        out["delta"] = {"kind": getattr(result, "delta_kind", "nothing")}
    out["graph_id"] = getattr(result, "graph_id", "")
    if getattr(result, "not_heard_yet", ""):
        out["not_heard_yet"] = out["channel"]
    return out


def waits_to_be_heard(
    service: "TerrariumService", session_id: str, channel: str
) -> dict[str, str]:
    """What the answer to a new wire says when another machine does not hear yet."""
    waits = not_heard_yet(service, session_id, channel)
    return {"not_heard_yet": channel} if waits else {}


def _disconnection_result_to_dict(result: Any) -> dict[str, Any]:
    """Serialize a :class:`DisconnectionResult` for the HTTP route.

    The dataclass exposes ``channels`` (the unwired channel names) and
    ``delta_kind``. The full ``TopologyDelta`` (with old/new graph ids
    and affected-creatures sets) is not surfaced on the result today;
    callers that need it should subscribe to the ``TOPOLOGY_CHANGED``
    engine event instead.
    """
    return {
        "channels": list(getattr(result, "channels", []) or []),
        "delta": {"kind": getattr(result, "delta_kind", "nothing")},
    }
