"""Expose process metrics and live runtime gauges through one snapshot route.

Histogram and rate data comes from the process-wide aggregator, while gauges
that represent current runtime state are read from sessions and their nodes.
Keeping both sources in one response lets dashboard consumers poll a
single endpoint. Histograms are recomputed on every request because the
calculation is cheap and caching would make the snapshot stale.
"""

from typing import Any

from fastapi import Depends

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.serving.process_metrics import get_aggregator
from kohakuterrarium.studio.node.sessions.here import ask_here, directory_of
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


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
    """Aggregator metrics and the current runtime gauges of ``service``.

    Session lookups use ``TerrariumService`` so counts aggregate across workers
    in lab-host mode.
    """
    if directory_of(service) is None:
        snapshot = get_aggregator().snapshot()
    else:
        # The creatures count in their own process.
        snapshot = await ask_here(service, "node.metrics")
    gauges = await run_in_io_executor(_session_gauges, service)
    connections = await service.node_call_each("creatures.mcp_connections", timeout=1.0)
    gauges["mcp_servers_connected"] = sum(connections.values())
    jobs = await service.node_call_each("creatures.running_jobs", timeout=1.0)
    gauges["jobs_running"] = sum(jobs.values())
    snapshot["gauges"] = gauges
    return snapshot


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
