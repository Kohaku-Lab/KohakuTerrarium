"""The sessions a worker already runs when it connects.

A host that was restarted knows nothing of them, and its workers kept them
running. What it needs to list, open and route them is read from the worker.
"""

import asyncio
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

from kohakuterrarium.external.access import normalize_capabilities
from kohakuterrarium.studio.sessions.deleting import delete_waiting_copies
from kohakuterrarium.studio.sessions.registry import (
    meta_for,
    register_session_meta,
)
from kohakuterrarium.studio.sessions.remote_meta import copy_usage_meta
from kohakuterrarium.terrarium.multi_node.bridges import learn_bridges
from kohakuterrarium.terrarium.multi_node.channel_edits import drop_deleted_channels
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.retire import retire_taken
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )
    from kohakuterrarium.terrarium.service.service import CreatureInfo

logger = get_logger(__name__)

ASK_AGAIN_SECONDS = 5.0


async def learn_sessions(service: "MultiNodeTerrariumService", node_id: str) -> None:
    """Enter what a worker that joined runs and this host does not know: its sessions
    and the teams they form with sessions on other nodes.

    The sessions deleted here while it was away are deleted there first. A worker
    that does not answer is asked again for as long as it is connected.
    """
    await delete_waiting_copies(service, node_id)
    while node_id in service.connected_nodes():
        creatures = await service.list_creatures()
        if node_id not in service.unanswered_nodes():
            if await drop_deleted_channels(service):
                creatures = await service.list_creatures()
            await _enter(service, node_id, creatures)
            await _join_teams(service, node_id)
            return
        await asyncio.sleep(ASK_AGAIN_SECONDS)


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
        if homes.get(graph_id) == node_id and graph_id not in known:
            graphs.setdefault(graph_id, []).append(creature)
    if not graphs:
        return
    try:
        facts = await service.node_call("sessions.live_facts", node=node_id)
    except Exception as exc:  # noqa: BLE001 - a worker without the operation
        logger.info("worker does not describe its sessions", error=str(exc))
        facts = {graph_id: {} for graph_id in graphs}
    for graph_id, members in graphs.items():
        # One that was started, resumed or stopped since is settled by that.
        if graph_id in known or graph_id not in facts:
            continue
        if retire_taken(service, node_id, graph_id):
            continue
        title = record_of(service).saved_title(graph_id)
        entry = _entry(node_id, members, facts[graph_id], title)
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


def _entry(
    node_id: str,
    creatures: Sequence["CreatureInfo"],
    fact: Mapping[str, Any],
    title: str,
) -> dict[str, Any]:
    """The metadata of a session, as the host keeps it of one it started."""
    lead = next((c for c in creatures if c.is_privileged), creatures[0])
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
    }
    if meta.get("created_at"):
        entry["created_at"] = meta["created_at"]
    if meta.get("config_type") == "terrarium":
        entry["kind"] = "terrarium"
    copy_usage_meta(entry, lead)
    return entry


__all__ = ["learn_sessions"]
