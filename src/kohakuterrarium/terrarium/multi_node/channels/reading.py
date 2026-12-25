"""Cluster-aware channel read paths for :class:`MultiNodeTerrariumService`.

Free functions keep cluster fan-out and merge logic separate from the
``MultiNodeTerrariumService`` delegators:

- :func:`cluster_members_for` — resolve a graph_id to the
  ``(node_id, member_sid)`` pairs of its cluster that run now; returns
  ``[]`` for non-cluster graphs.
- :func:`list_channels` — union channels across every cluster member's
  worker; asks the home worker of a non-cluster graph.
- :func:`channel_history` — union message history across every cluster
  member, dedup by ``message_id``, sort by ``timestamp``, slice to
  ``limit``; falls back to a direct read for non-cluster graphs.
"""

from collections.abc import Awaitable, Callable, Hashable, Iterable
from functools import partial
from typing import Any

from kohakuterrarium.terrarium.channels.answers import put_answers, take_answers
from kohakuterrarium.terrarium.multi_node.cluster import cluster_groups
from kohakuterrarium.terrarium.multi_node.late import NotYetError
from kohakuterrarium.terrarium.multi_node.names import graph_homes
from kohakuterrarium.terrarium.multi_node.soon import ask_soon
from kohakuterrarium.terrarium.graph.attendance import joined_info
from kohakuterrarium.terrarium.graph.topology import ChannelInfo
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def cluster_members_for(service, graph_id: str) -> list[tuple[str, str]]:
    """The ``(node_id, member_sid)`` parts of a cluster that can be asked now.

    ``graph_id`` is any part of it, also one whose machine is away or has not brought
    it back: that one is not in the answer. ``[]`` for a graph outside any cluster and
    for a cluster of which nothing runs.
    """
    team = next((m for m in cluster_groups(service).values() if graph_id in m), None)
    if team is None:
        return []
    linked = {sid: node for link in service._cluster_links for node, sid in link}
    homes = {} if team <= linked.keys() else graph_homes(service)
    there = {sid: linked.get(sid) or homes.get(sid) for sid in team}
    return [(node, sid) for sid, node in sorted(there.items()) if node]


def part_there(service, graph_id: str) -> str:
    """``graph_id``, or while it does not run another part of its cluster."""
    there = [sid for _node, sid in cluster_members_for(service, graph_id)]
    return graph_id if graph_id in there or not there else there[0]


async def part_with_channel(service, graph_id: str, name: str) -> str:
    """The graph to reach a channel of a session by: ``graph_id``, or while that does
    not run another part of its cluster that has the channel."""
    members = cluster_members_for(service, graph_id)
    if graph_id in {sid for _node, sid in members}:
        return graph_id
    for (_node, sid), channels in await channels_of(service, members):
        if isinstance(channels, BaseException):
            continue
        if any(channel.name == name for channel in channels):
            return sid
    return graph_id


async def ask_members(
    service,
    members: Iterable[tuple[str, str]],
    what: Hashable,
    ask: Callable[[Any, str], Awaitable[Any]],
) -> list[tuple[tuple[str, str], Any]]:
    """Ask the connected nodes of a cluster ``what``, each for its own graph.

    Of a late one the answer is what it said last, see :func:`ask_soon`.
    """
    there = [one for one in members if one[0] in service._remotes]
    answers = await ask_soon(
        service,
        [
            (node, (what, sid), partial(ask, service.service_for(node), sid))
            for node, sid in there
        ],
    )
    return [(one, answer) for one, (_node, answer) in zip(there, answers)]


async def channels_of(
    service, members: Iterable[tuple[str, str]]
) -> list[tuple[tuple[str, str], Any]]:
    """The channels that each of these graphs has, or why that is not known."""
    return await ask_members(
        service, members, "channels", lambda svc, sid: svc.list_channels(sid)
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
    members = cluster_members_for(service, graph_id)
    if members:
        found: dict[str, ChannelInfo] = {}
        for member, chans in await channels_of(service, members):
            if isinstance(chans, NotYetError):
                continue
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
    members = cluster_members_for(service, graph_id)
    if not members:
        node_id = await service._resolve_graph_home(graph_id)
        return await service.service_for(node_id).channel_history(
            graph_id, name, limit=limit, recorded=recorded
        )
    histories: list[list[dict[str, Any]]] = []
    for member, hist in await ask_members(
        service,
        members,
        ("history", name, limit, recorded),
        lambda svc, sid: svc.channel_history(sid, name, limit=limit, recorded=recorded),
    ):
        if isinstance(hist, (KeyError, NotYetError)):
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
