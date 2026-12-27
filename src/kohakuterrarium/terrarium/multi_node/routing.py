"""Routing + cache-management helpers for :mod:`multi_node_service`.

``MultiNodeTerrariumService`` keeps four caches that have to stay in
lock-step with worker membership:

- ``_home``: ``creature_id → node_id``.
- ``_creature_name_cache``: ``name → {(graph_id, node_id, creature_id)}``.
- ``_cluster_links``: ``frozenset[(node_id, graph_id)]`` pairs.
- ``_cross_subs``: per-subscription refcount keyed by ``(my_node,
  peer_node, graph_id, channel)``.

This module owns the bulk of the routing logic — list-fan-out cache
rebuild, per-node cache purge on disconnect, per-creature ``home``
resolution with stale-route retry, and the streaming subscribe fan-out
that merges every worker's event stream into one queue.

Helpers take the service as the first argument because routing operations must
update its caches atomically with worker membership.
"""

import asyncio
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from functools import partial
from typing import TYPE_CHECKING, Any, NamedTuple

from kohakuterrarium.core.output_wiring import ROOT_TARGET
from kohakuterrarium.errors import ConflictError
from kohakuterrarium.hosting.node_stopped import NodeStoppedError
from kohakuterrarium.laboratory._internal.app.heard import NodeSilentError
from kohakuterrarium.laboratory._internal.client import (
    RequestAbortedError,
    ServiceNotAvailableError,
)
from kohakuterrarium.terrarium.graph.identity import AmbiguousTargetError
from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.away.absent import absent_graphs
from kohakuterrarium.terrarium.multi_node.channels.reading import (
    cluster_members_for,
    part_there,
)
from kohakuterrarium.terrarium.multi_node.late import NotYetError
from kohakuterrarium.terrarium.multi_node.names import graph_homes, is_here, places
from kohakuterrarium.terrarium.multi_node.record import (
    HOST_NODE,
    Link,
    is_being_resumed,
    record_of,
)
from kohakuterrarium.terrarium.multi_node.soon import (
    ask_soon,
    known_last,
    list_again,
    list_soon,
    list_until,
)
from kohakuterrarium.terrarium.service.remote import CreatureNotHostedHere
from kohakuterrarium.terrarium.service.service import CreatureInfo
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)

# How long a worker has to say whether it has a graph nobody is known to hold.
_FIND_SECONDS = 5.0


class GraphHomeIntegrityError(ConflictError):
    """Two connected workers claim the same graph — a double-writer hazard.

    A graph has exactly one home worker (its canonical repository). If more than
    one worker reports the same graph id, routing a write to an arbitrary one
    would race two writers, so home resolution fails closed.
    """


def purge_node_caches(service: "MultiNodeTerrariumService", node_id: str) -> None:
    """Remove a worker and purge every per-node cache.

    Called by ``MultiNodeTerrariumService.drop_remote`` when a client
    disconnects so a departed worker leaves no stale routing state
    behind: ``_home`` (route lookup), ``_creature_name_cache`` (the
    sync output-wire resolver), ``_cluster_links`` (cluster fold in
    runtime_graph_snapshot), and ``_cross_subs`` (cross-node
    subscription bookkeeping). The host's record keeps it all for its return.
    """
    service._record.leave(service, node_id)
    service._remotes.pop(node_id, None)
    service._unanswered.pop(node_id, None)
    service._disputed = {one for one in service._disputed if one[0] != node_id}
    for (node, _graph), task in service._retiring.items():
        if node == node_id:
            task.cancel()
    # Drop home_node entries pointing at this client.
    for cid in [c for c, n in service._home.items() if n == node_id]:
        service._home.pop(cid, None)
    # Drop only identities hosted by the dead node; preserve same-name peers.
    for key, entries in list(service._creature_name_cache.items()):
        retained = {entry for entry in entries if entry[1] != node_id}
        if retained:
            service._creature_name_cache[key] = retained
        else:
            service._creature_name_cache.pop(key, None)
    # Drop cluster links touching the dead node on either endpoint.
    for link in [
        link
        for link in service._cluster_links
        if any(endpoint[0] == node_id for endpoint in link)
    ]:
        service._cluster_links.discard(link)
        getattr(service, "_cluster_link_refs", {}).pop(link, None)
    # Drop cross-sub bookkeeping referencing the dead node as either
    # ``my_node`` or ``peer_node``.
    for key in [k for k in service._cross_subs if k[0] == node_id or k[1] == node_id]:
        service._cross_subs.pop(key, None)


async def ids_elsewhere(service: object, node_id: str) -> set[str]:
    """Creature ids in use on connected nodes other than ``node_id``.

    A node counts with what it reported last; one that joined and reported nothing yet
    is asked.
    """
    if getattr(service, "_creature_name_cache", None) is None:
        return set()
    if not hasattr(service, "_remotes"):
        await service.list_creatures()
    elif new := set(service.connected_nodes()) - record_of(service).listed:
        await service.list_creatures(nodes=new)
    return cached_ids(service, without=node_id)


def cached_ids(service: object, *, without: str | None = None) -> set[str]:
    """Creature ids the nodes reported last, except those on node ``without``."""
    return {
        creature_id for _graph, node, creature_id in places(service) if node != without
    }


def graph_members(service: object, graph_id: str) -> set[str]:
    """Creature ids the nodes reported last in one graph."""
    return {
        creature_id
        for graph, _node, creature_id in places(service)
        if graph == graph_id
    }


def may_return(
    service: "MultiNodeTerrariumService", graph_id: str, target: str = ""
) -> bool:
    """Whether the team of a graph may get creatures back that are not there now, or
    one with the id or name ``target``.

    Their machine is away, or it was started again and their session is not resumed.
    While sessions are being resumed any creature may come.
    """
    record = record_of(service)
    if (
        record.gathering
        or record.joining
        or any(claim.resumes for claim in service._id_claims)
    ):
        return True
    broken = _broken_links(service, graph_id)
    if not target:
        return bool(broken)
    homes, record = graph_homes(service), record_of(service)
    missed = {end for link in broken for end in link if homes.get(end[1]) != end[0]}
    known = [record.creatures_of(place) for place in missed]
    return any(not creatures or _has(creatures, target) for creatures in known)


def is_coming(service: "MultiNodeTerrariumService", graph_id: str, target: str) -> bool:
    """Whether the creature with the id or name ``target`` may just be coming back to
    the team of a graph.

    That is one of a session that is about to be resumed, and any while one is resumed.
    """
    record = record_of(service)
    team = record.team_of(service, graph_id)
    if record.gathering or any(is_being_resumed(service, one) for one in team):
        return True
    return any(
        graph in team and _has(creatures, target)
        for (_node, graph), creatures in record.coming().items()
    )


def _has(creatures: Collection[CreatureInfo], target: str) -> bool:
    return any(target in (o.creature_id, o.name, *o.former_ids) for o in creatures)


def machines_missed(service: "MultiNodeTerrariumService", graph_id: str) -> list[str]:
    """The machines of a team that are not connected now."""
    nodes = {node for link in _broken_links(service, graph_id) for node, _ in link}
    return sorted(nodes - {HOST_NODE, *service.connected_nodes()})


def _broken_links(service: "MultiNodeTerrariumService", graph_id: str) -> list[Link]:
    """The links of a team that wait for one of their two ends."""
    record = record_of(service)
    broken = {*record.links, *(one.link for one in record.unheard)}
    team = record.team_of(service, graph_id)
    return [link for link in broken if any(graph in team for _node, graph in link)]


def is_starting(service: "MultiNodeTerrariumService", creature_id: str) -> bool:
    """Whether the session of a creature is being resumed: it may not run yet."""
    return any(
        is_being_resumed(service, graph_id)
        for graph_id, _node, _id in service.names.get(creature_id) or ()
    )


def is_missed(
    service: "MultiNodeTerrariumService", target: str | tuple[str, str]
) -> bool:
    """Whether a creature, or a graph and its channel, does not run for now: it is away or
    being resumed, or that failed."""
    if record_of(service).is_missed(target):
        return True
    if isinstance(target, tuple):
        return is_being_resumed(service, target[0])
    return is_starting(service, target)


async def resolve_home(
    service: "MultiNodeTerrariumService", creature_id: str
) -> str | None:
    if is_here(service, creature_id=creature_id):
        return service.node_id
    node_id = service._home.get(creature_id)
    # An entry of this computer is stale here, and one of a departed worker is
    # refreshed below.
    if node_id in service.connected_nodes():
        return node_id
    if (holder := record_of(service).holder(creature_id)) is None:
        await list_until(service, lambda _found: creature_id in service._home)
    elif holder in service.connected_nodes():
        await service.list_creatures(nodes={holder})
    node_id = service._home.get(creature_id)
    return node_id if node_id in service.connected_nodes() else None


async def creatures_in(
    service: Any,
    graph_ids: Collection[str],
    is_there: Callable[[Collection[CreatureInfo]], Any] = bool,
    *,
    now: bool = False,
) -> list[CreatureInfo]:
    """The creatures of these graphs.

    Only the machines that have them on record are asked. Every one is for a graph
    that is on no record, or that its machine does not run any more. Those of a late
    machine are as it said last; without what ``is_there`` looks for, it is waited for.
    Who gives them all an order asks for them ``now``: then every machine is waited for.
    """
    if all(is_here(service, graph_id=graph_id) for graph_id in graph_ids):
        found = await service.service_for(service.node_id).list_creatures()
        return [one for one in found if one.graph_id in graph_ids]
    if not hasattr(service, "_remotes"):
        found = await service.list_creatures()
        return [one for one in found if one.graph_id in graph_ids]
    homes = machines_of(service, graph_ids)
    asked = set(homes.values()) if len(homes) == len(set(graph_ids)) else None
    if now:
        found = await list_again(service, (), asked or set(service._remotes))
    elif asked is None:
        wanted = set(graph_ids)
        found = await list_until(
            service, lambda listed: wanted <= {one.graph_id for one in listed}
        )
    else:
        found, late = await list_soon(service, nodes=asked)
        there = {one.graph_id for one in found}
        is_new = late and not is_there([o for o in found if o.graph_id in graph_ids])
        if behind := {
            n for g, n in homes.items() if n in late and (is_new or g not in there)
        }:
            found = await list_again(service, found, behind)
            there = {one.graph_id for one in found}
        answered = service._remotes.keys() - service._unanswered.keys()
        if any(node in answered and g not in there for g, node in homes.items()):
            others = service._remotes.keys() - asked
            found = (*found, *await service.list_creatures(nodes=others))
    return [one for one in found if one.graph_id in graph_ids]


def machines_of(service: Any, graph_ids: Collection[str]) -> dict[str, str]:
    """The machine that each of these graphs is on, also one that is away.

    Without those that are on no record.
    """
    homes, record = graph_homes(service), record_of(service)
    found = {
        graph_id: (
            service.node_id
            if is_here(service, graph_id=graph_id)
            else homes.get(graph_id) or record.worker_of(graph_id)
        )
        for graph_id in graph_ids
    }
    return {graph_id: node for graph_id, node in found.items() if node}


async def creatures_called(service: Any, name: str) -> tuple[CreatureInfo, ...]:
    """The creatures of the machines that have one with this id or name on record.

    Those of every machine when there is none, or when it is not there any more; of a
    late one what it ran last.
    """
    names = getattr(service, "names", None)
    if nodes := {node for _graph, node, _id in names.get(name)} if names else set():
        found, _late = await list_soon(service, nodes=nodes)
        if _is_called(name, found) or nodes & service._unanswered.keys():
            return found
    return await list_until(service, partial(_is_called, name))


def _is_called(name: str, creatures: Collection[CreatureInfo]) -> bool:
    """Whether one of them has this id or name."""
    return any(name in (c.creature_id, c.name, c.config_name) for c in creatures)


class Unheard(NamedTuple):
    """A creature whose machine cannot say now that it runs it."""

    creature_id: str
    graph_id: str
    node: str
    connected: bool


def unheard_in(service: Any, graph_ids: Collection[str]) -> list[CreatureInfo]:
    """The creatures that the silent machines had in these graphs when last heard of."""
    return [
        info
        for node in sorted(getattr(service, "_unanswered", ()))
        for info in service._record.creatures.get(node, ())
        if info.graph_id in graph_ids
    ]


def unheard_creature(
    service: "MultiNodeTerrariumService", name: str, session_id: str | None
) -> Unheard | None:
    """The creature of a machine that is silent or away.

    ``name`` is an id or a name, looked up in the session's team or everywhere.
    """
    record = service._record
    team = record.team_of(service, session_id) if session_id else None
    for graph, node, creature in service._creature_name_cache.get(name, ()):
        if node in service._unanswered and (team is None or graph in team):
            return Unheard(creature, graph, node, True)
    for graph, node, creature in record.names.get(name, ()):
        away = record.away.get(creature) == (node, graph)
        if away and (team is None or graph in team):
            return Unheard(creature, graph, node, False)
    return None


async def graph_there(service: Any, graph_id: str) -> str | None:
    """The id of a graph that runs, None when no machine has it.

    While its machine is away, the id of another part of its team. A late machine is
    not waited for when the graph is on record.
    """
    if not hasattr(service, "_remotes"):
        graph = await service.get_graph(graph_id)
        return graph and graph.graph_id
    graph_id = part_there(service, graph_id)
    try:
        await resolve_graph_home(service, graph_id)
    except KeyError:
        return None
    return graph_id


async def resolve_graph_home(
    service: "MultiNodeTerrariumService", graph_id: str
) -> str:
    """The single node that homes ``graph_id``.

    A graph of this computer is found without asking anybody. The worker the host has
    on record for another one is asked alone, and believed to have it when it answers
    late or not at all; others that name it are ignored. For an
    unknown graph every connected worker is asked at once. ``KeyError`` when no node
    hosts the graph; the timeout of a worker when none of the others does;
    :class:`GraphHomeIntegrityError` when several name one that is not on record.
    """
    if is_here(service, graph_id=graph_id):
        return service.node_id
    record = service._record
    holder = graph_homes(service).get(graph_id) or record.holder(graph_id)
    if holder is not None and holder not in service._remotes:
        raise KeyError(f"graph {graph_id!r} runs on {holder!r}, which is not connected")
    if holder is not None:
        asked = service._remotes[holder].get_graph(graph_id)
        try:
            if await record.late.ask(holder, asked) is not None:
                return holder
        except (NotYetError, NodeSilentError):
            return holder
        except (KeyError, ServiceNotAvailableError):
            pass
    for attempt in range(2):
        epoch = getattr(service, "_membership_epoch", 0)
        nodes = [
            (node_id, svc)
            for node_id, svc in service._remotes.items()
            if node_id != service.node_id and not record.is_elsewhere(graph_id, node_id)
        ]
        answers = await ask_each(
            ((node_id, svc.get_graph(graph_id)) for node_id, svc in nodes),
            within=_FIND_SECONDS,
        )
        homes: list[str] = []
        silent: BaseException | None = None
        for node_id, answer in answers:
            # A worker without a runtime hosts no graph.
            if isinstance(answer, ServiceNotAvailableError):
                continue
            if isinstance(answer, TimeoutError):
                silent = answer
            elif isinstance(answer, BaseException):
                raise answer
            elif answer is not None:
                homes.append(node_id)
        if getattr(service, "_membership_epoch", 0) != epoch:
            if attempt == 0:
                continue
            raise GraphHomeIntegrityError(
                f"graph {graph_id!r} membership changed during home resolution; "
                "refusing to route on incomplete evidence"
            )
        if len(homes) > 1 and (owner := record.saved_owner(graph_id)) in homes:
            return owner
        if len(homes) > 1:
            raise GraphHomeIntegrityError(
                f"graph {graph_id!r} is claimed by multiple homes {sorted(homes)!r}; "
                "refusing to route (single home-writer invariant)"
            )
        if homes:
            return homes[0]
        if silent is not None:
            raise silent
        raise KeyError(f"graph {graph_id!r} not found on any connected node")
    raise AssertionError("unreachable")


async def route_per_creature(
    service: "MultiNodeTerrariumService", creature_id: str, fn
):
    """Resolve home, call ``fn(service)``, retry once on stale routing.

    Worker-side mutations that bypass the multi-node service (an
    LLM-driven ``group_remove_node`` tool call, or a direct
    ``engine.remove_creature(...)`` on a worker) leave ``_home`` stale.
    Routed ops then hit a worker that no longer hosts the creature and
    the adapter signals :class:`CreatureNotHostedHere`.  We catch THAT
    specifically — not generic :class:`KeyError`, which might surface
    from inside a successful op and would cause a destructive
    double-side-effect on retry.  After invalidating the cache and
    re-resolving we try once more; failure on the retry surfaces as
    :class:`KeyError` (the creature is genuinely gone).
    """
    node_id = await resolve_home(service, creature_id)
    if node_id is None:
        raise KeyError(creature_id)
    try:
        return await fn(service.service_for(node_id))
    except CreatureNotHostedHere:
        service._home.pop(creature_id, None)
        retry_node = await resolve_home(service, creature_id)
        if retry_node is None or retry_node == node_id:
            raise KeyError(creature_id) from None
        try:
            return await fn(service.service_for(retry_node))
        except CreatureNotHostedHere:
            raise KeyError(creature_id) from None


async def creature_graph_id(
    service: "MultiNodeTerrariumService", creature_id: str
) -> str | None:
    """Look up the actual engine ``graph_id`` of a creature on its
    home worker.  Returns ``None`` when the creature is unknown.

    Used to rewrite a route-layer ``graph_id`` (which may be a
    cluster's primary id, not the worker's own engine graph) to the id
    the worker's engine actually has — without this rewrite
    ``wire_creature`` on a peer-worker's creature 400s because the
    passed graph_id doesn't exist on that worker.
    """
    home = await resolve_home(service, creature_id)
    if home is None:
        return None
    try:
        info = await service.service_for(home).get_creature_info(creature_id)
    except (KeyError, Exception):
        return None
    return getattr(info, "graph_id", None) if info is not None else None


async def resolve_cluster_target(
    service: "MultiNodeTerrariumService", creature_id: str, target: str
) -> str | None:
    """The id of ``target`` when it lives in another graph of the cluster.

    ``None`` leaves the target to the home node: it is ``root``, matches a
    creature of the caller's own graph, or matches nothing in the cluster. An
    exact id wins over a name; a name shared by several members is refused.
    """
    if not target or target == ROOT_TARGET:
        return None
    graph_id = await creature_graph_id(service, creature_id)
    if graph_id is None:
        return None
    members = {sid for _, sid in cluster_members_for(service, graph_id)} | {graph_id}
    named = [
        info
        for info in await creatures_in(service, members, partial(_is_called, target))
        if target in (info.creature_id, info.name, getattr(info, "config_name", None))
    ]
    matches = [info for info in named if info.creature_id == target] or named
    if not matches or any(info.graph_id == graph_id for info in matches):
        return None
    if len(matches) > 1:
        raise AmbiguousTargetError(
            creature_id,
            target,
            graph_id,
            tuple(sorted(info.creature_id for info in matches)),
        )
    return matches[0].creature_id


async def stream_subscribe(service: "MultiNodeTerrariumService", filter):
    """Fan-out: start a subscription on every node, merge into one stream.

    A node that joins later is heard from then on, and the node process of this
    computer after each of its starts. Without such a process the stream ends with
    the last subscription.
    """
    queue: asyncio.Queue = asyncio.Queue()
    active = 0
    pumps: dict[str, tuple[Any, asyncio.Task]] = {}
    # Nodes that started again while the subscription before was still ending.
    started: set[str] = set()

    async def pump(node_id, svc):
        try:
            async for ev in svc.subscribe(filter):
                await queue.put(ev)
        except (RequestAbortedError, NodeStoppedError) as exc:
            # It is heard again once it is back.
            logger.debug("a machine left before it told of events", error=str(exc))
        except Exception:
            logger.exception("subscribe pump failed")
        finally:
            await queue.put(node_id)

    def hear(node_id: str) -> None:
        nonlocal active
        svc = service._remotes.get(node_id)
        heard, task = pumps.get(node_id, (None, None))
        if svc is None:
            return
        if heard is svc and not task.done():
            started.add(node_id)
            return
        pumps[node_id] = (svc, asyncio.create_task(pump(node_id, svc)))
        active += 1

    def hear_own() -> None:
        hear(HOST_NODE)

    own = service.directory
    for node_id in service._remotes:
        hear(node_id)
    service.on_remote.append(hear)
    if own is not None:
        own.on_start.append(hear_own)

    try:
        while active > 0 or own is not None:
            ev = await queue.get()
            if isinstance(ev, str):
                active -= 1
                # Asking a process that sleeps would wake it; it is heard at its start.
                sleeps = ev == HOST_NODE and own is not None and own.asleep
                if ev in started and not sleeps:
                    hear(ev)
                started.discard(ev)
                continue
            yield ev
    finally:
        service.on_remote.remove(hear)
        if own is not None:
            own.on_start.remove(hear_own)
        for _svc, task in pumps.values():
            task.cancel()


@dataclass(frozen=True)
class _Graphs:
    """What one machine tells of its graphs; its version counts what was asked too."""

    graphs: list[dict[str, Any]]
    version: int = field(compare=False)


async def _graphs_of(remote: Any) -> _Graphs:
    snap = await remote.runtime_graph_snapshot()
    return _Graphs(snap.get("graphs", []), int(snap.get("version", 0)))


async def runtime_graph_snapshot_fanout(
    service: "MultiNodeTerrariumService", *, now: bool = False
) -> tuple[list[dict[str, Any]], int]:
    """Collect each worker's runtime-graph snapshot.

    Returns ``(engine_graphs, version)`` where ``engine_graphs`` is the
    union of every worker's ``graphs`` list and ``version`` is the max
    reported version. Workers that are away or do not answer have their
    graphs in it as they were known last, see :func:`absent_graphs`; a late one has
    them as it told them last. ``now`` is for who decides something: a late one is
    waited for.
    """
    snaps: list[_Graphs] = []
    if now:
        behind = set(service._unanswered)
        silent = [node_id for node_id in service._remotes if node_id in behind]
        answers = await ask_each(
            (node_id, _graphs_of(svc))
            for node_id, svc in service._remotes.items()
            if node_id not in behind
        )
    else:
        silent = []
        answers = await ask_soon(
            service,
            [
                (node_id, "runtime graph", partial(_graphs_of, svc))
                for node_id, svc in service._remotes.items()
            ],
        )
        behind = known_last(service)
    for node_id, answer in answers:
        if isinstance(answer, BaseException) or node_id in behind:
            if not isinstance(answer, (NotYetError, _Graphs)):
                logger.warning(
                    "runtime_graph_snapshot failed on %s", node_id, exc_info=answer
                )
            if node_id in service._remotes:
                silent.append(node_id)
        else:
            snaps.append(answer)
    engine_graphs: list[dict[str, Any]] = []
    version = 0
    for snap in snaps:
        engine_graphs.extend(snap.graphs)
        version = max(version, snap.version)
    return [*engine_graphs, *absent_graphs(service, silent)], version


__all__ = [
    "GraphHomeIntegrityError",
    "Unheard",
    "creature_graph_id",
    "creatures_called",
    "creatures_in",
    "graph_homes",
    "is_coming",
    "is_here",
    "is_missed",
    "machines_missed",
    "machines_of",
    "purge_node_caches",
    "resolve_cluster_target",
    "graph_there",
    "resolve_graph_home",
    "resolve_home",
    "route_per_creature",
    "runtime_graph_snapshot_fanout",
    "stream_subscribe",
    "unheard_creature",
    "unheard_in",
]
