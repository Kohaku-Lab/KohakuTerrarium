"""Cluster-aware channel read paths for :class:`MultiNodeTerrariumService`.

Free functions keep cluster fan-out and merge logic separate from the
``MultiNodeTerrariumService`` delegators:

- :func:`cluster_members_for` — resolve a graph_id to its cluster's
  ``(node_id, member_sid)`` pairs via the shared ``cluster_fold``
  algorithm; returns ``[]`` for non-cluster graphs.
- :func:`list_channels` — union channels across every cluster member's
  worker; asks the home worker of a non-cluster graph.
- :func:`channel_history` — union message history across every cluster
  member, dedup by ``message_id``, sort by ``timestamp``, slice to
  ``limit``; falls back to a direct read for non-cluster graphs.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from kohakuterrarium.terrarium.channels.answers import put_answers, take_answers
from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.cluster import cluster_groups
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.graph.attendance import joined_info
from kohakuterrarium.terrarium.graph.topology import ChannelInfo
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def cluster_members_for(service, graph_id: str) -> list[tuple[str, str]]:
    """List ``(node_id, member_sid)`` pairs for ``graph_id``.

    Reads ``service._cluster_links`` (via the shared
    :func:`cluster_fold.cluster_groups` algorithm) to discover all sids
    that belong to the same cluster as ``graph_id``.  Each sid is paired
    with the node currently hosting it (looked up via the
    ``(node_id, gid)`` endpoints stored in ``_cluster_links``), so the
    caller can fan out to the worker that actually holds that member's
    session store.

    Returns ``[]`` when ``graph_id`` is not part of any cluster
    (single-worker / not-yet-known).
    """
    groups = cluster_groups(service)
    if not groups:
        return []
    for primary, member_sids in groups.items():
        if graph_id != primary and graph_id not in member_sids:
            continue
        sid_to_node: dict[str, str] = {}
        for pair in service._cluster_links:
            for node_id, sid in pair:
                if sid in member_sids:
                    sid_to_node[sid] = node_id
        return [
            (sid_to_node[sid], sid) for sid in sorted(member_sids) if sid in sid_to_node
        ]
    return []


def members_to_read(service, graph_id: str) -> list[tuple[str, str]]:
    """The parts of a session that can say now what its channels have.

    Those of :func:`cluster_members_for`; while the machine of ``graph_id`` itself is
    away, the other parts of its team. ``[]`` for a session on one machine.
    """
    members = cluster_members_for(service, graph_id)
    if members:
        return members
    record = record_of(service)
    team = record.team_of(service, graph_id)
    parts = {sid: node for link in record.links for node, sid in link if sid in team}
    if parts.get(graph_id) in (None, *service._remotes):
        return []
    return [
        (parts[sid], sid) for sid in sorted(parts) if parts[sid] in service._remotes
    ]


def part_there(service, graph_id: str) -> str:
    """``graph_id``, or while its machine is away another part of its team."""
    members = members_to_read(service, graph_id)
    return next(
        (sid for _node, sid in members if sid == graph_id),
        members[0][1] if members else graph_id,
    )


async def part_with_channel(service, graph_id: str, name: str) -> str:
    """The graph to reach a channel of a session by: ``graph_id``, or another part of
    its team that has the channel while the machine of that one is away."""
    if cluster_members_for(service, graph_id):
        return graph_id
    for (_node, sid), channels in await _ask_members(
        service,
        members_to_read(service, graph_id),
        lambda svc, sid: svc.list_channels(sid),
    ):
        if isinstance(channels, BaseException):
            continue
        if any(channel.name == name for channel in channels):
            return sid
    return graph_id


async def _ask_members(
    service,
    members: list[tuple[str, str]],
    ask: Callable[[Any, str], Awaitable[Any]],
) -> list[tuple[tuple[str, str], Any]]:
    """Ask the connected nodes of a cluster at once, each for its own graph."""
    return await ask_each(
        ((node_id, sid), ask(service.service_for(node_id), sid))
        for node_id, sid in members
        if node_id in service._remotes
    )


async def list_channels(service, graph_id: str) -> tuple[ChannelInfo, ...]:
    """Cluster channels are replicated on every member worker's
    engine.  Returning the first hit only would lose channels that exist
    on a peer member (e.g. the user wired a channel cross-node from
    worker-B's side — the replica is registered on worker-A's engine but
    per-member channel state can diverge in principle).  Fan out across
    all cluster members and union by channel name; for a non-cluster
    graph this degenerates to the single-worker case.
    """
    members = members_to_read(service, graph_id)
    if members:
        found: dict[str, ChannelInfo] = {}
        for member, chans in await _ask_members(
            service, members, lambda svc, sid: svc.list_channels(sid)
        ):
            if isinstance(chans, BaseException):
                logger.warning("list_channels failed on %s", member, exc_info=chans)
                continue
            for ch in chans:
                known = found.get(ch.name)
                found[ch.name] = ch if known is None else joined_info(known, ch)
        return tuple(found.values())
    try:
        node_id = await service._resolve_graph_home(graph_id)
    except KeyError:
        return ()
    return await service.service_for(node_id).list_channels(graph_id)


def join_histories(histories: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """What several machines recorded of one channel, each message once, in order."""
    merged: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    # Each machine knows who of its own creatures answered.
    answers = [take_answers(messages) for messages in histories]
    for message in (one for messages in histories for one in messages):
        message_id = message.get("message_id") if isinstance(message, dict) else None
        if message_id:
            if message_id in seen_ids:
                continue
            seen_ids.add(message_id)
        merged.append(message)
    for given in answers:
        put_answers(merged, given)
    # An older worker gives only the written time.
    clock = "ts" if all("ts" in m for m in merged) else "timestamp"
    merged.sort(key=lambda m: m.get(clock) or ("" if clock == "timestamp" else 0))
    return merged


async def channel_history(
    service,
    graph_id: str,
    name: str,
    *,
    limit: int | None = None,
    recorded: bool = False,
) -> list[dict[str, Any]]:
    """Cluster channels record their messages independently on
    each member's session store (a send on worker-A's side fires the
    broadcast cross-sub to worker-B, but each side records the message
    into its own engine's channel object).  Asking only the cluster
    primary's home returns half the conversation.  Walk every cluster
    member, merge by message time, dedup by ``message_id`` when
    present.
    """
    members = members_to_read(service, graph_id)
    if not members:
        node_id = await service._resolve_graph_home(graph_id)
        return await service.service_for(node_id).channel_history(
            graph_id, name, limit=limit, recorded=recorded
        )
    histories: list[list[dict[str, Any]]] = []
    for member, hist in await _ask_members(
        service,
        members,
        lambda svc, sid: svc.channel_history(sid, name, limit=limit, recorded=recorded),
    ):
        if isinstance(hist, KeyError):
            continue
        if isinstance(hist, BaseException):
            logger.warning(
                "channel_history of %s failed on %s", name, member, exc_info=hist
            )
            continue
        histories.append(hist)
    merged = join_histories(histories)
    if limit is not None and limit >= 0:
        return merged[-limit:] if limit else []
    return merged
