"""Cross-node channel replication helpers for :mod:`multi_node_service`.

The composite ``MultiNodeTerrariumService`` keeps every worker's engine
graph isolated; cross-node ``connect`` / ``disconnect`` and lazy
``wire_creature`` replication need a small body of shared logic to:

- Replicate a named channel onto a peer node's graph (idempotently).
- Find a channel only inside the same logical cluster component.
- Cross-subscribe the broadcast adapter so messages flow.
- Track cluster-link bookkeeping for the runtime-graph fold.
- Record the subscriptions for clean teardown.

Each helper receives the service explicitly because replication mutates its
cluster-link and cross-subscription caches.
"""

import asyncio
from collections.abc import Collection, Iterable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.channels.channels import channel_between
from kohakuterrarium.terrarium.events import (
    ConnectionResult,
    DisconnectionResult,
)
from kohakuterrarium.terrarium.graph.identity import GraphNameConflictError
from kohakuterrarium.terrarium.multi_node.channels.earlier import send_earlier
from kohakuterrarium.terrarium.multi_node.channels.hearing import (
    forget_hearing,
    hearing,
    stop_hearing,
)
from kohakuterrarium.terrarium.multi_node.channels.reading import (
    cluster_members_for,
    graphs_with,
)
from kohakuterrarium.terrarium.multi_node.channels.subscribing import SubscribesOthers
from kohakuterrarium.terrarium.multi_node.late import SOON_SECONDS, NotYetError
from kohakuterrarium.terrarium.multi_node.record import (
    Bridge,
    record_of,
    teams_changed,
)
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.service.dto import CreatureInfo
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)

# The machine that hears waits itself for the one that sends.
_PARTED_SECONDS = 2 * SOON_SECONDS


async def local_broadcast_adapter(
    service: "MultiNodeTerrariumService",
) -> SubscribesOthers | None:
    """What tells the machines to hear each other's channels.

    ``None`` for a service that runs no creatures here, or without the adapter."""
    if getattr(service, "directory", None) is not None:
        return SubscribesOthers(service.host)
    if service.local is None:
        return None
    return getattr(service.local.engine, "_broadcast_adapter", None)


def record_cluster_link(
    service: "MultiNodeTerrariumService",
    link: frozenset[tuple[str, str]],
) -> None:
    """Record one independently removable bridge between two engine graphs."""
    refs = getattr(service, "_cluster_link_refs", None)
    if refs is None:
        refs = {}
        service._cluster_link_refs = refs
    current = refs.get(link)
    if current is None:
        current = 1 if link in service._cluster_links else 0
    refs[link] = current + 1
    service._cluster_links.add(link)
    sync = getattr(service, "team_sync", None)
    if sync is not None:
        sync.wake(min(graph_id for _node, graph_id in link))
    teams_changed(service)


def drop_cluster_link(
    service: "MultiNodeTerrariumService",
    link: frozenset[tuple[str, str]],
) -> None:
    """Remove one bridge while retaining the logical link for remaining channels."""
    refs = getattr(service, "_cluster_link_refs", None)
    if refs is None:
        refs = {}
        service._cluster_link_refs = refs
    current = refs.get(link)
    if current is None:
        current = 1 if link in service._cluster_links else 0
    if current <= 1:
        refs.pop(link, None)
        service._cluster_links.discard(link)
        teams_changed(service)
        return
    refs[link] = current - 1


async def subscribe(
    service: "MultiNodeTerrariumService",
    hearer: tuple[str, str],
    sender: tuple[str, str],
    channel: str,
    others: Collection[str] = (),
) -> str:
    """Let one worker graph hear another's channel; why it failed, or empty.

    ``others`` of its machine begin to hear the same with it. It counts as wanted from
    the start: who passes the channel on at the same time does not end it. What failed
    is tried again in the background until it is heard or taken off.
    """
    (my_node, my_graph), (peer_node, peer_graph) = hearer, sender
    key = (my_node, peer_node, peer_graph, channel)
    bcast = await local_broadcast_adapter(service)
    now = service._cross_subs.get(key, frozenset())
    unheard, bridge = record_of(service).unheard, Bridge(hearer, sender, channel)
    if bcast is None or (my_graph in now and bridge not in unheard):
        return ""
    waiting = record_of(service).subscriptions
    waiting[key] = waiting.get(key, frozenset()) | {my_graph}
    try:
        await bcast.proxy_subscribe(
            proxy_node=my_node,
            peer_node=peer_node,
            graph_id=peer_graph,
            channel=channel,
            target_graph_id=my_graph,
            others=others,
        )
    except Exception as exc:
        logger.exception("cross-node broadcast subscribe failed", channel=channel)
        record_of(service).unheard.add(bridge)
        service.group.kin.look_now()
        return f"{my_node!r} does not hear {channel!r} of {peer_node!r}: {exc}"
    heard = record_of(service).subscriptions.pop(key, frozenset()) | {my_graph}
    service._cross_subs[key] = service._cross_subs.get(key, frozenset()) | heard
    record_of(service).unheard.discard(bridge)
    return ""


async def unsubscribe(
    service: "MultiNodeTerrariumService",
    key: tuple[str, str, str, str],
    target_graph: str | None,
) -> None:
    """Undo :func:`subscribe` for one graph, None: for all that heard the channel.

    For a worker that is away also once it is back. One that is late does it by itself.
    """
    my_node, peer_node, peer_graph, channel = key
    stop_hearing(service, key, target_graph)
    left, record = hearing(service, key), record_of(service)
    record.unheard -= {
        one
        for one in record.unheard
        if one.subscription == key and (not left or one.hearer[1] == target_graph)
    }
    if not {my_node, peer_node} <= set(service._remotes):
        record.unended[key] = target_graph
    bcast = await local_broadcast_adapter(service)
    if bcast is None or my_node not in service._remotes:
        return
    told = bcast.proxy_unsubscribe(
        proxy_node=my_node,
        peer_node=peer_node,
        graph_id=peer_graph,
        channel=channel,
        target_graph_id=target_graph,
    )
    try:
        await record.late.ask(my_node, told, within=_PARTED_SECONDS)
    except NotYetError:
        logger.info("a machine stops hearing a channel later", node=my_node)
    except Exception:
        logger.debug("cross-node broadcast unsubscribe failed", exc_info=True)


def forget_graphs(service: Any, graph_ids: Iterable[str]) -> None:
    """Drop every link and subscription record of graphs that are gone.

    What they heard counts as heard no more, so that it is subscribed to again when
    one of them is resumed.
    """
    gone = set(graph_ids)
    links = getattr(service, "_cluster_links", None) or set()
    refs = getattr(service, "_cluster_link_refs", None) or {}
    for link in [k for k in {*links, *refs} if any(gid in gone for _node, gid in k)]:
        links.discard(link)
        refs.pop(link, None)
    record_of(service).forget(gone)
    forget_hearing(service, gone)
    teams_changed(service)


def _graph_aliases(
    creatures: Iterable["CreatureInfo"], graph_ids: Collection[str]
) -> dict[str, set[str]]:
    """What the creatures of these graphs are called: name -> their ids."""
    aliases: dict[str, set[str]] = {}
    for info in creatures:
        if info.graph_id not in graph_ids:
            continue
        for alias in {info.name, getattr(info, "config_name", None)}:
            if alias:
                aliases.setdefault(alias, set()).add(info.creature_id)
    return aliases


def _logical_graph_members(
    service: "MultiNodeTerrariumService",
    node_id: str,
    graph_id: str,
) -> set[tuple[str, str]]:
    """Return the complete logical component containing one worker graph."""
    members = set(cluster_members_for(service, graph_id))
    return members or {(node_id, graph_id)}


async def guard_names_across(
    service: "MultiNodeTerrariumService",
    sender_home: str,
    sender_graph: str,
    receiver_home: str,
    receiver_graph: str,
) -> None:
    """Refuse to link two sessions in which the same creature name is used."""
    sender_members = _logical_graph_members(service, sender_home, sender_graph)
    receiver_members = _logical_graph_members(service, receiver_home, receiver_graph)
    if sender_members & receiver_members:
        return
    nodes = {node for node, _graph in sender_members | receiver_members}
    listed = await service.list_creatures(nodes=nodes)
    sender_aliases, receiver_aliases = (
        _graph_aliases(listed, {graph for _node, graph in members})
        for members in (sender_members, receiver_members)
    )
    conflicts = sorted(set(sender_aliases) & set(receiver_aliases))
    if not conflicts:
        return
    alias = conflicts[0]
    raise GraphNameConflictError(
        graph_id=f"{sender_graph}+{receiver_graph}",
        name=alias,
        creature_ids=tuple(sorted(sender_aliases[alias] | receiver_aliases[alias])),
    )


async def cross_node_connect(
    service: "MultiNodeTerrariumService",
    sender_id: str,
    receiver_id: str,
    sender_home: str,
    receiver_home: str,
    channel: str | None,
) -> ConnectionResult:
    """Cross-node connect — both sides host part of the graph.

    Workflow:
      1. Resolve / create the channel name (auto if not given).
      2. Ensure both nodes have a channel object of that name in the
         receiver's graph.
      3. Make the two graphs one team, so that the receiver is given what the
         sender's side has of the channel.
      4. Wire sender's send-side on sender's node.
      5. Wire receiver's listen-side on receiver's node.
      6. Cross-subscribe via terrarium.broadcast so sender's local
         sends forward to receiver's node, where the inject path
         replays into the local channel registry and fires the
         receiver's listener.
    """
    info_send = await service.service_for(sender_home).get_creature_info(sender_id)
    info_recv = await service.service_for(receiver_home).get_creature_info(receiver_id)
    if info_send is None:
        raise KeyError(sender_id)
    if info_recv is None:
        raise KeyError(receiver_id)
    chan_name = channel or channel_between(info_send.name, info_recv.name)
    sides = ((sender_home, info_send.graph_id), (receiver_home, info_recv.graph_id))
    members = set().union(*(_logical_graph_members(service, *one) for one in sides))
    # At once, so that a late machine is waited for only one time.
    _, having = await asyncio.gather(
        guard_names_across(service, *sides[0], *sides[1]),
        graphs_with(service, sorted(members), chan_name),
    )
    having = sorted({*having, *sides})
    # Another pair of the two graphs may use the channel already.
    key = (receiver_home, sender_home, info_send.graph_id, chan_name)
    is_new = info_recv.graph_id not in hearing(service, key)
    # Both nodes need the channel object — add_channel is idempotent
    # at the engine layer when the channel already exists, but we
    # wrap each in try/except to tolerate that.
    for node_id, gid in sides:
        record_of(service).deleted_channels.is_back(gid, chan_name)
        try:
            await service.service_for(node_id).add_channel(gid, chan_name)
        except Exception:
            logger.debug("add_channel on %s for %s already present", node_id, chan_name)
    sender, receiver = sides
    link = frozenset({sender, receiver})
    if is_new:
        record_cluster_link(service, link)
    # Per-side wiring.
    try:
        await wire_in_team(service, sender, sender_id, chan_name, "send", having)
        await wire_in_team(service, receiver, receiver_id, chan_name, "listen", having)
    except Exception:
        if is_new:
            drop_cluster_link(service, link)
        raise
    # Cross-subscribe — ask receiver_home to subscribe ITSELF to
    # sender_home so sender's local sends fan out to the receiver.
    # The host can't issue ``subscribe`` directly because the
    # subscribe-side records the *calling* node, and that's the host,
    # not receiver_home.  ``proxy_subscribe`` round-trips so the
    # subscription topology matches the wire direction.
    failed = await subscribe(service, receiver, sender, chan_name)
    return ConnectionResult(
        channel=chan_name,
        graph_id=info_send.graph_id,
        delta_kind="cross_node",
        not_heard_yet=failed,
    )


async def cross_node_disconnect(
    service: "MultiNodeTerrariumService",
    sender_id: str,
    receiver_id: str,
    sender_home: str,
    receiver_home: str,
    channel: str | None,
    heard_by_others: Collection[str],
) -> DisconnectionResult:
    """Take the wire off on each side; the caller settles links and subscriptions.

    The sender goes on with the channels ``heard_by_others`` of its team."""
    info_send = await service.service_for(sender_home).get_creature_info(sender_id)
    info_recv = await service.service_for(receiver_home).get_creature_info(receiver_id)
    if info_send is None:
        raise KeyError(sender_id)
    if info_recv is None:
        raise KeyError(receiver_id)
    chan_name = channel or ""
    if not chan_name:
        # No channel name — best effort: cross-side disconnect of ALL
        # channels both creatures share.  For now this is a no-op
        # since the API caller is expected to pass the channel name.
        # Surface as an explicit error.
        raise ValueError("cross-node disconnect requires an explicit channel name")
    if chan_name not in heard_by_others:
        await service.service_for(sender_home).wire_creature(
            info_send.graph_id, sender_id, chan_name, "send", enabled=False
        )
    await service.service_for(receiver_home).wire_creature(
        info_recv.graph_id, receiver_id, chan_name, "listen", enabled=False
    )
    return DisconnectionResult(
        channels=[chan_name],
        delta_kind="cross_node",
    )


async def wire_in_team(
    service: "MultiNodeTerrariumService",
    place: tuple[str, str],
    creature_id: str,
    channel: str,
    direction: str,
    having: Collection[tuple[str, str]] | None = None,
) -> None:
    """Put the creature of ``place`` on a channel of its team; ``having`` is as for
    :func:`ensure_channel_replicated`."""
    node_id, graph_id = place
    await ensure_channel_replicated(
        service, node_id, graph_id, channel, direction=direction, having=having
    )
    if direction == "listen" and cluster_members_for(service, graph_id):
        await send_earlier(service, graph_id, creature_id, channel, node_id)
    await service._route_per_creature(
        creature_id,
        lambda svc: svc.wire_creature(graph_id, creature_id, channel, direction),
    )


async def ensure_channel_replicated(
    service: "MultiNodeTerrariumService",
    target_node: str,
    target_graph: str,
    channel: str,
    *,
    direction: str | None = None,
    having: Collection[tuple[str, str]] | None = None,
) -> None:
    """Replicate ``channel`` onto ``target_graph`` if it lives elsewhere.

    Fan out across the other nodes of the cluster for the graphs that host a
    channel with the same name; declare it on the target graph where it is
    missing, and subscribe the graphs to each other so messages flow. ``having`` are
    those graphs, for who knows them already.

    The ``direction`` argument controls the cross-subscription
    topology:

    - ``"listen"`` (default) — the target listens to the remote
      source's sends: target_node subscribes to source_node's
      ``(source_graph, channel)`` sends.
    - ``"send"`` — the target sends; the remote side should receive:
      source_node subscribes to target_node's
      ``(target_graph, channel)`` sends.
    - ``None`` — install both subscriptions (most permissive; used
      for the privileged-``root`` wire path which doesn't tell us the
      direction).
    """
    target_svc = service.service_for(target_node)
    try:
        existing = await target_svc.list_channels(target_graph)
    except KeyError:
        # graph_id unknown to this node — let the downstream wire
        # call raise the canonical error.
        return
    if having is None:
        having = await graphs_with_channel(
            service, channel, exclude=target_node, graph_id=target_graph
        )
    sources = [place for place in having if place[0] != target_node]
    if not sources:
        # Without the channel anywhere the wire call raises the canonical error.
        return
    record_of(service).deleted_channels.is_back(target_graph, channel)
    missing = not any(getattr(c, "name", None) == channel for c in existing)
    if missing:
        try:
            await target_svc.add_channel(target_graph, channel)
        except Exception:
            logger.debug(
                "replicate channel %s on %s: already present (race-OK)",
                channel,
                target_node,
            )
    target = (target_node, target_graph)
    for source in sources:
        # The pair makes ``runtime_graph_snapshot`` draw the two as one graph.
        link = frozenset({target, source})
        if missing or link not in service._cluster_links:
            record_cluster_link(service, link)
        if direction in (None, "listen"):
            await subscribe(service, target, source, channel)
        if direction in (None, "send"):
            await subscribe(service, source, target, channel)


async def graphs_with_channel(
    service: "MultiNodeTerrariumService",
    channel: str,
    *,
    exclude: str,
    graph_id: str,
) -> list[tuple[str, str]]:
    """The ``(node, graph)`` pairs of a graph's cluster that host ``channel``."""
    members = cluster_members_for(service, graph_id)
    others = [one for one in members if one[0] != exclude]
    return await graphs_with(service, others, channel)


__all__ = [
    "cross_node_connect",
    "cross_node_disconnect",
    "drop_cluster_link",
    "ensure_channel_replicated",
    "forget_graphs",
    "graphs_with_channel",
    "guard_names_across",
    "local_broadcast_adapter",
    "record_cluster_link",
    "subscribe",
    "unsubscribe",
    "wire_in_team",
]
