"""Take in what the machines answered when they were asked what they run.

It is checked against what is known: which machine a creature or graph belongs to, and
what changed since the question. An answer may come long after it.
"""

import asyncio
from collections.abc import Collection, Iterable
from typing import TYPE_CHECKING, Any, NamedTuple

from kohakuterrarium.laboratory._internal.client import RequestTimeoutError
from kohakuterrarium.terrarium.multi_node.away.retire import retire_copy
from kohakuterrarium.terrarium.multi_node.names import graph_homes, is_here
from kohakuterrarium.terrarium.multi_node.record import (
    Asked,
    is_being_resumed,
    record_of,
    resumed_on,
    teams_changed,
)
from kohakuterrarium.terrarium.service.dto import CreatureInfo
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)


class ListBegun(NamedTuple):
    """What was known when the machines were asked for their creatures."""

    asked: Asked
    known: set[tuple[str, str, str]]


def begin_list(service: "MultiNodeTerrariumService") -> ListBegun:
    """Call this before the machines are asked, for :func:`take_in`."""
    entries = service._creature_name_cache.values()
    return ListBegun(service._record.ask(), {one for each in entries for one in each})


async def list_creatures_of(
    service: "MultiNodeTerrariumService", nodes: Collection[str]
) -> tuple[CreatureInfo, ...]:
    """The creatures of these machines, each of which is waited for.

    Of one that gives no answer what was known before stays, and
    ``service.unanswered_nodes`` names it.
    """
    asked = [(node, svc) for node, svc in service._remotes.items() if node in nodes]
    if not asked:
        return ()
    begun = begin_list(service)
    answers = await asyncio.gather(
        *(svc.list_creatures() for _, svc in asked), return_exceptions=True
    )
    return take_in(service, [(*one, a, begun) for one, a in zip(asked, answers)])


def take_in(
    service: "MultiNodeTerrariumService",
    answers: Iterable[tuple[str, Any, Any, ListBegun]],
) -> tuple[CreatureInfo, ...]:
    """Know what these machines run; the creatures among it that are theirs.

    Each comes with the client that was asked, its answer or exception, and what was
    known when it was asked.
    """
    record = service._record
    # A worker that left while it was asked is known to the record alone.
    answered = [
        (node_id, record.current(node_id, begun.asked, resp), begun)
        for node_id, svc, resp, begun in answers
        if service._remotes.get(node_id) is svc
    ]

    # Start from the prior cache so failing workers' entries survive.
    merged_cache: dict[str, set[tuple[str, str, str]]] = {
        key: set(value) for key, value in service._creature_name_cache.items()
    }
    # For workers that successfully reported, their list IS
    # authoritative — drop any stale entries we may have for them
    # before re-adding what they reported now.
    results: list[CreatureInfo] = []
    reported = {
        node_id: {one for c in resp for one in (c.creature_id, c.graph_id)}
        for node_id, resp, _begun in answered
        if not isinstance(resp, BaseException)
    }
    linked = set(service._cluster_links)
    group = getattr(service, "group", None)
    for node_id in reported.keys() & record.left.keys() if group else ():
        group.kin.returns(node_id)
    back = record.reported(service, reported)
    joined = {g for link in service._cluster_links - linked for _node, g in link}
    for graph_id in joined | set(back):
        service.team_sync.wake(graph_id)
    homes = back | graph_homes(service)
    creatures_at = dict(service._home)
    for node_id, resp, begun in answered:
        if isinstance(resp, BaseException):
            _note_unanswered(service, node_id, resp)
            continue
        if service._unanswered.pop(node_id, None) is not None:
            logger.info("worker %s answers again", node_id)
            service.team_sync.wake_node(node_id)
        # Authoritative refresh for this node: drop any cache rows that
        # point at this node so creature removals propagate. What was added
        # since it was asked stays.
        for key, entries in list(merged_cache.items()):
            retained = {
                entry
                for entry in entries
                if entry[1] != node_id or entry not in begun.known
            }
            if retained:
                merged_cache[key] = retained
            else:
                merged_cache.pop(key, None)
        record.listed_by(node_id, resp)
        for c in resp:
            unsettled = is_being_resumed(service, c.graph_id)
            if record.is_elsewhere(c.graph_id, node_id):
                if not unsettled:
                    retire_copy(service, node_id, c.graph_id)
                continue
            # What its worker no longer reports is free for another one.
            holder = homes.get(c.graph_id) or record.holder(c.graph_id) or node_id
            if holder != node_id and c.graph_id in reported.get(holder, {c.graph_id}):
                if not unsettled:
                    _keep_out(service, node_id, c.graph_id, holder)
                continue
            holder = service._home.get(c.creature_id)
            if c.creature_id not in reported.get(holder, {c.creature_id}):
                service._home.pop(c.creature_id, None)
            if not bind_home(service, c.creature_id, node_id):
                continue
            homes[c.graph_id] = node_id
            results.append(c)
            identity = (c.graph_id, node_id, c.creature_id)
            merged_cache.setdefault(c.name, set()).add(identity)
            config_name = getattr(c, "config_name", None)
            if config_name:
                merged_cache.setdefault(config_name, set()).add(identity)
            merged_cache.setdefault(c.creature_id, set()).add(identity)
    # Adapters hold the live cache object, and a thread that reads it never finds it empty.
    cache = service._creature_name_cache
    cache.update(merged_cache)
    for key in cache.keys() - merged_cache.keys():
        del cache[key]
    if group is not None:
        group.kin.follow()
    messages = getattr(service, "messages", None)
    if messages is not None and service._home != creatures_at:
        messages.try_now()
    teams_changed(service)
    return tuple(results)


def _note_unanswered(
    service: "MultiNodeTerrariumService", node_id: str, exc: BaseException
) -> None:
    """Remember why a worker did not answer; log it once until it answers again."""
    if node_id not in service._remotes:
        return
    if node_id not in service._unanswered:
        expected = isinstance(exc, RequestTimeoutError)
        logger.warning(
            "worker %s did not list its creatures: %s",
            node_id,
            exc,
            exc_info=None if expected else exc,
        )
    service._unanswered[node_id] = str(exc) or type(exc).__name__


def bind_home(service: object, creature_id: str, node_id: str) -> bool:
    """Record that ``creature_id`` runs on ``node_id``.

    False when another node holds that creature, connected or away: it stays there.
    """
    home = getattr(service, "_home", None)
    if not isinstance(home, dict):
        return False
    if is_here(service, creature_id=creature_id):
        holder = service.node_id
    elif node_id == getattr(service, "node_id", ""):
        # Removed since it was listed.
        return False
    else:
        holder = home.get(creature_id)
        if holder not in service._remotes or holder == service.node_id:
            holder = record_of(service).holder(creature_id)
    if holder not in (None, node_id):
        _note_disputed(service, node_id, holder, creature_id)
        return False
    home[creature_id] = node_id
    return True


def _note_disputed(service: object, node_id: str, holder: str, what: str) -> bool:
    """Log once that a worker names a creature or graph of another as its own.

    True the first time.
    """
    disputed = getattr(service, "_disputed", set())
    if (node_id, what) in disputed:
        return False
    disputed.add((node_id, what))
    logger.warning("worker %s names %s, which runs on %s", node_id, what, holder)
    return True


def _keep_out(
    service: "MultiNodeTerrariumService", node_id: str, graph_id: str, holder: str
) -> None:
    """Leave out a graph a worker names although ``holder`` has it.

    When the saved session names one of the two, the other one stops its copy.
    """
    if not _note_disputed(service, node_id, holder, graph_id):
        return
    owner = service._record.saved_owner(graph_id)
    if owner in (node_id, holder):
        resumed_on(service, graph_id, owner)


__all__ = ["ListBegun", "begin_list", "bind_home", "list_creatures_of", "take_in"]
