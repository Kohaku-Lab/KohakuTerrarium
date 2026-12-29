"""The sessions of workers that this host did not start itself.

A worker runs some already when it connects, and a merge or a split there ends one
and begins another. What the host needs to list, open and route them is read from the
worker.
"""

import asyncio
from collections.abc import Collection, Mapping, Sequence
from typing import TYPE_CHECKING, Any

from kohakuterrarium.llm.profiles.access import normalize_capabilities
from kohakuterrarium.studio.sessions.deleting import delete_waiting_copies
from kohakuterrarium.studio.sessions.pearls.copies import delete_waiting_pearls
from kohakuterrarium.studio.sessions.registry import (
    meta_for,
    register_session_meta,
)
from kohakuterrarium.studio.sessions.remote_meta import copy_usage_meta, take_status
from kohakuterrarium.studio.sessions.stop.remote import mark_members, stop_members
from kohakuterrarium.studio.sessions.store_attach import mirror_dir
from kohakuterrarium.terrarium.multi_node.away.left_behind import carry_out
from kohakuterrarium.terrarium.multi_node.away.retire import retire_taken
from kohakuterrarium.terrarium.multi_node.bridges import learn_bridges
from kohakuterrarium.terrarium.multi_node.channels.replication import forget_graphs
from kohakuterrarium.terrarium.multi_node.clocks import clock_ahead, times_here
from kohakuterrarium.terrarium.multi_node.record import is_being_resumed, record_of
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.terrarium.multi_node.soon import list_soon, tell_shown
from kohakuterrarium.terrarium.session.own_order import ORDER_KEY, order_in
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )
    from kohakuterrarium.terrarium.service.dto import CreatureInfo

logger = get_logger(__name__)

ASK_AGAIN_SECONDS = 5.0
# The first pause and the longest before a worker is asked again to delete something.
DELETE_AGAIN_SECONDS = (5.0, 300.0)


async def learn_sessions(service: "MultiNodeTerrariumService", node_id: str) -> None:
    """Enter what a worker that joined runs and this host does not know: its sessions
    and the teams they form with sessions on other nodes.

    The sessions and pearls deleted here while it was away are deleted there first. A worker
    that does not answer is asked again for as long as it is connected.
    """
    await delete_waiting_copies(service, node_id)
    await delete_waiting_pearls(service, node_id)
    while node_id in service.connected_nodes():
        creatures = await service.list_creatures(nodes={node_id})
        if node_id not in service.unanswered_nodes():
            if await carry_out(service):
                creatures = await service.list_creatures(nodes={node_id})
            _leave_taken(service, node_id)
            await _enter(service, node_id, creatures)
            await _join_teams(service, node_id)
            if service.team_names is not None:
                homes = graph_homes(service).items()
                back = [graph_id for graph_id, node in homes if node == node_id]
                await service.team_names.came_back(back)
            return
        await asyncio.sleep(ASK_AGAIN_SECONDS)


async def keep_deleting(service: "MultiNodeTerrariumService", node_id: str) -> None:
    """Ask a connected worker again for the copies and pearls it did not delete.

    After a longer pause each time, until it has done so; runs until it is cancelled.
    """
    left = record_of(service).not_deleted[node_id]
    while True:
        await left.wait()
        pause, longest = DELETE_AGAIN_SECONDS
        while left.is_set():
            await asyncio.sleep(pause)
            left.clear()
            try:
                await delete_waiting_copies(service, node_id)
                await delete_waiting_pearls(service, node_id)
            except Exception as exc:  # noqa: BLE001 - it is tried again
                logger.warning(
                    "what a machine has to delete was not read",
                    node_id=node_id,
                    error=str(exc),
                )
                left.set()
            pause = min(2 * pause, longest)


async def stop_returned(
    service: "MultiNodeTerrariumService", session_id: str, node_id: str, end: bool
) -> None:
    """Stop a session of a worker that is back, or ``end`` its conversation.

    The files of one that does not run any more are marked.
    """
    meta = meta_for(service)
    how = {"meta": meta, "mirror_dir": mirror_dir(service), "end_conversation": end}
    if graph_homes(service).get(session_id) != node_id:
        await mark_members(service, [session_id], **how)
        meta.pop(session_id, None)
        forget_graphs(service, [session_id])
        return
    if session_id not in meta:
        there = await service.list_creatures(nodes={node_id})
        await _enter(service, node_id, there)
    await stop_members(service, [session_id], **how)


async def follow_sessions(
    service: "MultiNodeTerrariumService",
    *,
    nodes: Collection[str] | None = None,
    wait: bool = False,
) -> None:
    """Take in what the workers run now, or those of ``nodes`` alone.

    Sessions that ended leave the registry, those that a merge or a split began come
    in, and the others get their present creatures and status. What a worker that
    does not answer ran last stays. So does that of one that answers late, but for a
    session or a first creature that it had no more: such a session goes once the
    machine says so. With ``wait`` the ``nodes`` are waited for.
    """
    late: set[str] = set()
    try:
        if wait:
            creatures = await service.list_creatures(nodes=nodes)
        else:
            creatures, late = await list_soon(service, nodes=nodes)
    except Exception as exc:  # noqa: BLE001 - what is known stays
        logger.debug("creatures of the workers not read", error=str(exc))
        return
    answered = set(getattr(service, "connected_nodes", tuple)())
    answered -= late | set(getattr(service, "unanswered_nodes", dict)())
    if nodes is not None:
        answered &= set(nodes)
    sessions: dict[str, dict[str, Any]] = {}
    for creature in creatures:
        sessions.setdefault(creature.graph_id, {})[creature.creature_id] = creature
    changed: dict[str, list[str]] = {}
    unknown: dict[str, list[str]] = {}
    unlisted: list[tuple[str, dict[str, Any]]] = []
    for session_id, meta in list(meta_for(service).items()):
        node = meta.get("on_node")
        if is_being_resumed(service, session_id):
            continue
        members = sessions.get(session_id)
        if node in late:
            if members is None:
                if not record_of(service).is_expected((node, session_id)):
                    unlisted.append((session_id, meta))
            elif meta.get("creature_id") not in members:
                # Its other creatures and its name are read when it answers in time.
                _take_lead(meta, members)
            continue
        if node not in answered:
            continue
        if members is None:
            # One that its worker is about to bring back stays known.
            if not record_of(service).is_expected((node, session_id)):
                await _drop_ended(service, session_id, meta)
            continue
        if _take_members(meta, members):
            changed.setdefault(node, []).append(session_id)
        if ORDER_KEY not in meta:
            unknown.setdefault(node, []).append(session_id)
    for node in changed.keys() | unknown.keys():
        others = changed.get(node, [])
        await _read_changed(service, node, others, unknown.get(node, []))
    for node in answered - record_of(service).joining:
        await _enter(service, node, creatures)
    await asyncio.gather(*(_drop_ended_late(service, *one) for one in unlisted))


async def _drop_ended(
    service: "MultiNodeTerrariumService", session_id: str, meta: dict[str, Any]
) -> None:
    """Forget a session if its worker says that it does not run it."""
    try:
        graph = await service.service_for(meta["on_node"]).get_graph(session_id)
    except Exception:  # noqa: BLE001 - no answer is no end
        return
    if graph is None:
        _forget(service, session_id, meta)


async def _drop_ended_late(
    service: "MultiNodeTerrariumService", session_id: str, meta: dict[str, Any]
) -> None:
    """:func:`_drop_ended` for a machine that answers late: when its answer comes, who
    shows the session is told."""
    node = meta["on_node"]

    async def is_ended() -> bool:
        return await service.service_for(node).get_graph(session_id) is None

    def came_late(answer: Any, _is_news: bool) -> None:
        if answer is True and _forget(service, session_id, meta):
            tell_shown(service)

    late = record_of(service).late
    try:
        said = await late.soon(node, ("ended", session_id), is_ended, came_late)
    except Exception:  # noqa: BLE001 - no answer is no end
        return
    if said.value and not said.is_kept:
        _forget(service, session_id, meta)


def _forget(
    service: "MultiNodeTerrariumService", session_id: str, meta: dict[str, Any]
) -> bool:
    """Forget a session that ended; False when it was begun again since, or is about to."""
    known = meta_for(service)
    if known.get(session_id) is not meta or is_being_resumed(service, session_id):
        return False
    if record_of(service).is_expected((meta["on_node"], session_id)):
        return False
    del known[session_id]
    return True


def _take_members(meta: dict[str, Any], members: Mapping[str, "CreatureInfo"]) -> bool:
    """Update a session with the creatures it has now; whether they are others."""
    before = set(meta.get("creature_ids") or [meta.get("creature_id")])
    _take_lead(meta, members)
    meta["creature_ids"] = list(members)
    return before != set(members)


def _take_lead(meta: dict[str, Any], members: Mapping[str, "CreatureInfo"]) -> None:
    """Show a session with the status of its first creature, another one if that left."""
    lead = members.get(meta.get("creature_id") or "")
    if lead is None:
        lead = _lead(members.values())
        meta["creature_id"] = lead.creature_id
        # The model that is known is that of the one before.
        meta["model"] = meta["llm_name"] = ""
        meta.pop("token_usage", None)
    take_status(meta, lead)


async def _read_changed(
    service: "MultiNodeTerrariumService",
    node_id: str,
    changed: Sequence[str],
    unknown: Sequence[str],
) -> None:
    """Call sessions that a merge or a split ``changed`` as their worker does, and take
    the order of their lists from it, and that of ``unknown`` ones."""
    known = meta_for(service)
    ids = {*changed, *unknown}
    before = {one: (known.get(one) or {}).get(ORDER_KEY) for one in ids}
    facts = await _facts_of(service, node_id, ids)
    for session_id in ids & facts.keys():
        fact = facts[session_id]
        if (meta := known.get(session_id)) is None or fact.get("comes_back"):
            continue
        said = fact.get("meta") or {}
        if session_id in changed and said.get("name"):
            meta["name"] = said["name"]
        # What the user arranged meanwhile is newer.
        if not fact.get("unread") and meta.get(ORDER_KEY) is before[session_id]:
            meta[ORDER_KEY] = order_in(said)


async def _facts_of(
    service: "MultiNodeTerrariumService", node_id: str, session_ids: Collection[str]
) -> dict[str, dict[str, Any]]:
    """What a worker tells of its sessions; empty facts from one that cannot."""
    try:
        return await service.node_call("sessions.live_facts", node=node_id)
    except Exception as exc:  # noqa: BLE001 - a worker without the operation
        logger.info("worker does not describe its sessions", error=str(exc))
        return {session_id: {} for session_id in session_ids}


def _leave_taken(service: "MultiNodeTerrariumService", node_id: str) -> None:
    """Give up the sessions of a worker that somebody took while it was away without
    asking this host, as ``kt resume --here`` in a terminal does."""
    known, homes = meta_for(service), graph_homes(service)
    for graph_id, meta in list(known.items()):
        if meta.get("on_node") != node_id or homes.get(graph_id) != node_id:
            continue
        if is_being_resumed(service, graph_id):
            continue
        if retire_taken(service, node_id, graph_id):
            del known[graph_id]


async def _enter(
    service: "MultiNodeTerrariumService",
    node_id: str,
    creatures: Sequence["CreatureInfo"],
) -> None:
    known = meta_for(service)
    homes = graph_homes(service)
    graphs: dict[str, list["CreatureInfo"]] = {}
    for creature in creatures:
        graph_id = creature.graph_id
        if homes.get(graph_id) != node_id or graph_id in known:
            continue
        if not is_being_resumed(service, graph_id):
            graphs.setdefault(graph_id, []).append(creature)
    if not graphs:
        return
    facts = await _facts_of(service, node_id, graphs)
    for graph_id, members in graphs.items():
        # One that was started, resumed or stopped since is settled by that.
        if graph_id in known or graph_id not in facts:
            continue
        if retire_taken(service, node_id, graph_id):
            continue
        title = record_of(service).saved_title(graph_id)
        fact = times_here(facts[graph_id], clock_ahead(service, node_id))
        entry = _entry(node_id, members, fact, title)
        register_session_meta(service, graph_id, entry)
        logger.info("Session found on a worker", session_id=graph_id, on_node=node_id)


async def _join_teams(service: "MultiNodeTerrariumService", node_id: str) -> None:
    """Ask a worker once for its teams: later changes to them pass through this host."""
    told = record_of(service).told_teams
    if node_id in told:
        return
    try:
        bridges = await service.node_call("sessions.bridges", node=node_id)
    except Exception as exc:  # noqa: BLE001 - a worker without the operation
        logger.info("worker does not tell its teams", error=str(exc))
        return
    told.add(node_id)
    await learn_bridges(service, node_id, bridges)


def _lead(creatures: Collection["CreatureInfo"]) -> "CreatureInfo":
    """The creature a session is shown with first."""
    first, *_others = creatures
    return next((one for one in creatures if one.is_privileged), first)


def _entry(
    node_id: str,
    creatures: Sequence["CreatureInfo"],
    fact: Mapping[str, Any],
    title: str,
) -> dict[str, Any]:
    """The metadata of a session, as the host keeps it of one it started."""
    lead = _lead(creatures)
    meta = fact.get("meta") or {}
    entry = {
        "name": title or meta.get("name") or meta.get("terrarium_name") or lead.name,
        "config_path": meta.get("config_path") or "",
        "pwd": meta.get("pwd") or "",
        "on_node": node_id,
        "creature_id": lead.creature_id,
        "creature_name": lead.name,
        "creature_ids": [creature.creature_id for creature in creatures],
        "remote_session_path": fact.get("path") or "",
        "conversation_id": meta.get("conversation_id") or "",
        "model": lead.model,
        "llm_name": lead.llm_name,
        "is_privileged": lead.is_privileged,
        "running": lead.is_running,
        "capabilities": normalize_capabilities(getattr(lead, "capabilities", None)),
        ORDER_KEY: order_in(meta),
    }
    if meta.get("created_at"):
        entry["created_at"] = meta["created_at"]
    if meta.get("config_type") == "terrarium":
        entry["kind"] = "terrarium"
    copy_usage_meta(entry, lead)
    return entry


__all__ = ["follow_sessions", "keep_deleting", "learn_sessions", "stop_returned"]
