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
from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.channels import cluster_members_for
from kohakuterrarium.terrarium.multi_node.record import (
    Link,
    record_of,
    teams_changed,
)
from kohakuterrarium.terrarium.multi_node.subscribing import SubscribesOthers
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)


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


def record_cross_sub(
    service: "MultiNodeTerrariumService",
    my_node: str,
    peer_node: str,
    graph_id: str,
    channel: str,
) -> None:
    """Track cross-node subscriptions for teardown bookkeeping."""
    service._cross_subs[(my_node, peer_node, graph_id, channel)] = 1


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
) -> str:
    """Let one worker graph hear another's channel; why it failed, or empty."""
    (my_node, my_graph), (peer_node, peer_graph) = hearer, sender
    key = (my_node, peer_node, peer_graph, channel)
    bcast = await local_broadcast_adapter(service)
    if bcast is None or key in service._cross_subs:
        return ""
    try:
        await bcast.proxy_subscribe(
            proxy_node=my_node,
            peer_node=peer_node,
            graph_id=peer_graph,
            channel=channel,
            target_graph_id=my_graph,
        )
    except Exception as exc:
        logger.exception("cross-node broadcast subscribe failed", channel=channel)
        return f"{my_node!r} does not hear {channel!r} of {peer_node!r}: {exc}"
    record_cross_sub(service, *key)
    return ""


async def unsubscribe(
    service: "MultiNodeTerrariumService",
    key: tuple[str, str, str, str],
    target_graph: str | None,
) -> None:
    """Undo :func:`subscribe`; for a worker that is away also once it is back."""
    my_node, peer_node, peer_graph, channel = key
    service._cross_subs.pop(key, None)
    record = record_of(service)
    record.subscriptions.pop(key, None)
    record.unheard -= {one for one in record.unheard if one.subscription == key}
    if not {my_node, peer_node} <= set(service._remotes):
        record.unended[key] = target_graph
    bcast = await local_broadcast_adapter(service)
    if bcast is None or my_node not in service._remotes:
        return
    try:
        await bcast.proxy_unsubscribe(
            proxy_node=my_node,
            peer_node=peer_node,
            graph_id=peer_graph,
            channel=channel,
            target_graph_id=target_graph,
        )
    except Exception:
        logger.debug("cross-node broadcast unsubscribe failed", exc_info=True)


def _heard_by(
    links: Iterable[Link], graph_ids: Collection[str]
) -> set[tuple[str, str, str]]:
    """What these graphs may hear by their links: machine, other machine and graph."""
    return {
        (node, *other)
        for link in links
        for node, graph_id in link
        if graph_id in graph_ids
        for other in link - {(node, graph_id)}
    }


def forget_graphs(service: Any, graph_ids: Iterable[str]) -> None:
    """Drop every link and subscription record of graphs that are gone.

    What their machine heard for them alone counts as heard no more, so that it is
    subscribed to again when one of them is resumed.
    """
    gone = set(graph_ids)
    links = getattr(service, "_cluster_links", None) or set()
    refs = getattr(service, "_cluster_link_refs", None) or {}
    record = record_of(service)
    known = {*links, *refs, *record.links}
    others = {graph_id for link in known for _node, graph_id in link} - gone
    unheard = _heard_by(known, gone) - _heard_by(
        [link for link in known if not any(gid in gone for _node, gid in link)], others
    )
    for link in [k for k in {*links, *refs} if any(gid in gone for _node, gid in k)]:
        links.discard(link)
        refs.pop(link, None)
    record.forget(gone)
    subs = getattr(service, "_cross_subs", None) or {}
    for held in (subs, record.subscriptions):
        for key in [k for k in held if k[2] in gone or k[:3] in unheard]:
            held.pop(key)
    teams_changed(service)


async def _graph_aliases(remote: Any, graph_id: str) -> dict[str, set[str]]:
    aliases: dict[str, set[str]] = {}
    for info in await remote.list_creatures():
        if info.graph_id != graph_id:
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


async def _logical_graph_aliases(
    service: "MultiNodeTerrariumService",
    members: set[tuple[str, str]],
) -> dict[str, set[str]]:
    """Collect aliases across every worker-local graph in one component."""
    alias_sets = await asyncio.gather(
        *(
            _graph_aliases(service.service_for(node_id), graph_id)
            for node_id, graph_id in sorted(members)
        )
    )
    aliases: dict[str, set[str]] = {}
    for member_aliases in alias_sets:
        for alias, creature_ids in member_aliases.items():
            aliases.setdefault(alias, set()).update(creature_ids)
    return aliases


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
    sender_aliases, receiver_aliases = await asyncio.gather(
        _logical_graph_aliases(service, sender_members),
        _logical_graph_aliases(service, receiver_members),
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
      3. Wire sender's send-side on sender's node.
      4. Wire receiver's listen-side on receiver's node.
      5. Cross-subscribe via terrarium.broadcast so sender's local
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
    await guard_names_across(
        service,
        sender_home,
        info_send.graph_id,
        receiver_home,
        info_recv.graph_id,
    )
    chan_name = channel or channel_between(info_send.name, info_recv.name)
    # Another pair of the two graphs may use the channel already.
    key = (receiver_home, sender_home, info_send.graph_id, chan_name)
    is_new = key not in service._cross_subs
    # Both nodes need the channel object — add_channel is idempotent
    # at the engine layer when the channel already exists, but we
    # wrap each in try/except to tolerate that.
    for node_id, gid in (
        (sender_home, info_send.graph_id),
        (receiver_home, info_recv.graph_id),
    ):
        try:
            await service.service_for(node_id).add_channel(gid, chan_name)
        except Exception:
            logger.debug("add_channel on %s for %s already present", node_id, chan_name)
    # Per-side wiring.
    await service.wire_creature(
        info_send.graph_id, sender_id, chan_name, "send", enabled=True
    )
    await service.wire_creature(
        info_recv.graph_id, receiver_id, chan_name, "listen", enabled=True
    )
    # Cross-subscribe — ask receiver_home to subscribe ITSELF to
    # sender_home so sender's local sends fan out to the receiver.
    # The host can't issue ``subscribe`` directly because the
    # subscribe-side records the *calling* node, and that's the host,
    # not receiver_home.  ``proxy_subscribe`` round-trips so the
    # subscription topology matches the wire direction.
    await subscribe(
        service,
        (receiver_home, info_recv.graph_id),
        (sender_home, info_send.graph_id),
        chan_name,
    )
    # Cluster-graph linkage: connect() over a cross-site bridge also
    # makes sender's graph and receiver's graph one logical cluster.
    # Record it for ``runtime_graph_snapshot``.
    if is_new:
        record_cluster_link(
            service,
            frozenset(
                {
                    (sender_home, info_send.graph_id),
                    (receiver_home, info_recv.graph_id),
                }
            ),
        )
    return ConnectionResult(
        channel=chan_name,
        graph_id=info_send.graph_id,
        delta_kind="cross_node",
    )


async def _still_used(
    service: "MultiNodeTerrariumService",
    sender: tuple[str, str],
    hearer: tuple[str, str],
    channel: str,
) -> bool:
    """Whether a creature of ``hearer`` still hears one of ``sender`` on ``channel``."""
    sides = []
    for (node, graph_id), edges in (
        (sender, "send_channels"),
        (hearer, "listen_channels"),
    ):
        members = await service.service_for(node).list_creatures()
        sides.append(
            any(
                channel in getattr(one, edges)
                for one in members
                if one.graph_id == graph_id
            )
        )
    return all(sides)


async def cross_node_disconnect(
    service: "MultiNodeTerrariumService",
    sender_id: str,
    receiver_id: str,
    sender_home: str,
    receiver_home: str,
    channel: str | None,
) -> DisconnectionResult:
    """Cross-node disconnect — undo wire on each side and unsubscribe
    the cross-forward."""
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
    await service.wire_creature(
        info_send.graph_id, sender_id, chan_name, "send", enabled=False
    )
    await service.wire_creature(
        info_recv.graph_id, receiver_id, chan_name, "listen", enabled=False
    )
    if await _still_used(
        service,
        (sender_home, info_send.graph_id),
        (receiver_home, info_recv.graph_id),
        chan_name,
    ):
        # Others of the two graphs go on sending and hearing over it.
        return DisconnectionResult(channels=[chan_name], delta_kind="cross_node")
    await unsubscribe(
        service,
        (receiver_home, sender_home, info_send.graph_id, chan_name),
        info_recv.graph_id,
    )
    # Cluster-graph linkage cleanup: the matching frozenset recorded
    # in ``connect`` (or by ``ensure_channel_replicated``) must be
    # removed so ``runtime_graph_snapshot`` stops folding the two
    # engine graphs into one cluster after the bridge is gone.
    link_key = frozenset(
        {
            (sender_home, info_send.graph_id),
            (receiver_home, info_recv.graph_id),
        }
    )
    drop_cluster_link(service, link_key)
    return DisconnectionResult(
        channels=[chan_name],
        delta_kind="cross_node",
    )


async def ensure_channel_replicated(
    service: "MultiNodeTerrariumService",
    target_node: str,
    target_graph: str,
    channel: str,
    *,
    direction: str | None = None,
) -> None:
    """Replicate ``channel`` onto ``target_graph`` if it lives elsewhere.

    Fan out across the other nodes of the cluster for the graphs that host a
    channel with the same name; declare it on the target graph where it is
    missing, and subscribe the graphs to each other so messages flow.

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
    sources = await graphs_with_channel(
        service, channel, exclude=target_node, graph_id=target_graph
    )
    if not sources:
        # Without the channel anywhere the wire call raises the canonical error.
        return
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
    answers = await ask_each(
        (member, service._remotes[member[0]].list_channels(member[1]))
        for member in cluster_members_for(service, graph_id)
        if member[0] != exclude and member[0] in service._remotes
    )
    return [
        member
        for member, channels in answers
        if not isinstance(channels, BaseException)
        and any(getattr(item, "name", None) == channel for item in channels)
    ]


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
    "record_cross_sub",
    "subscribe",
    "unsubscribe",
]
