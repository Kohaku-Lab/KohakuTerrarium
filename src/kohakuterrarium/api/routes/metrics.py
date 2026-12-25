"""Expose process metrics and live runtime gauges through one snapshot route.

Counters, histograms and rates are those of every process that runs creatures of the
caller, here and on other machines, added up; gauges that represent current runtime
state are read from sessions and their nodes. Keeping both in one response lets
dashboard consumers poll a single endpoint.
"""

import asyncio
from collections.abc import Collection
from typing import Any

from fastapi import Depends

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.hosting.process_metrics import added_up, get_aggregator
from kohakuterrarium.studio.node.sessions.here import directory_of
from kohakuterrarium.terrarium.multi_node.record import HOST_NODE, record_of
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()

# How long a machine has to answer.
_ANSWER_SECONDS = 1.0


def _session_lifecycle():
    from kohakuterrarium.studio.sessions import lifecycle

    return lifecycle


@router.get("/snapshot")
async def metrics_snapshot(
    service: TerrariumService = Depends(get_service),
) -> dict[str, Any]:
    """Return aggregator metrics augmented with current runtime gauges."""
    return await read_metrics(service)


async def read_metrics(service: TerrariumService) -> dict[str, Any]:
    """The numbers of all processes of ``service`` and its current runtime gauges.

    ``not_counted`` names the machines whose numbers are missing, because they are away
    or do not answer.
    """
    told, connections, jobs = await asyncio.gather(
        *(
            service.node_call_each(name, timeout=_ANSWER_SECONDS, soon=True)
            for name in (
                "node.metrics",
                "creatures.mcp_connections",
                "creatures.running_jobs",
            )
        )
    )
    # A machine with an older KT tells its numbers in a way that does not add up.
    told = {node: one for node, one in told.items() if "process" in one}
    parts = list(told.values())
    if directory_of(service) is None:
        # Creatures of this computer count in this process.
        parts.append(await run_in_io_executor(get_aggregator().told))
    gauges = await run_in_io_executor(_session_gauges, service)
    gauges["mcp_servers_connected"] = sum(connections.values())
    gauges["jobs_running"] = sum(jobs.values())
    return {
        **added_up(parts),
        "gauges": gauges,
        "not_counted": _not_counted(service, told),
    }


def _not_counted(service: TerrariumService, told: Collection[str]) -> list[str]:
    connected = list(getattr(service, "connected_nodes", tuple)())
    if directory_of(service) is not None:
        connected.append(HOST_NODE)
    away = {one["node_id"] for one in record_of(service).absent_workers()}
    return sorted({*connected, *away} - set(told))


def _session_gauges(service: TerrariumService) -> dict[str, int]:
    """Count sessions and creatures (blocking).

    A session with at most one creature is classified as solo; larger sessions
    are multi-creature terrariums.
    """
    sessions_lifecycle = _session_lifecycle()
    sessions = list(sessions_lifecycle.list_sessions(service))
    creatures_running = sum(1 for s in sessions if s.creatures <= 1)
    terrariums_running = sum(1 for s in sessions if s.creatures > 1)

    # Session summaries may not include the complete creature collection.
    # Fetch each full session before summing all active creatures.
    creatures_total = 0
    for s in sessions:
        try:
            full = sessions_lifecycle.get_session(service, s.session_id)
            creatures_total += len(full.creatures)
        except Exception:  # pragma: no cover — defensive
            pass

    return {
        "agents_running": creatures_total,
        "creatures_running": creatures_running,
        "terrariums_running": terrariums_running,
        "sessions_open": len(sessions),
    }
