"""Expose a deployment-oriented snapshot of lab mode and client membership.

Unlike node-management routes, this endpoint returns an empty standalone
snapshot instead of 404 so deployment dashboards can represent a single-host
installation without a separate error path.
"""

from typing import Any

from fastapi import APIRouter, Request

from kohakuterrarium import __version__
from kohakuterrarium.laboratory._internal.protocol import LAB_PROTOCOL_VERSION

router = APIRouter()


@router.get("/status")
async def lab_status(request: Request) -> dict[str, Any]:
    """Return lab mode, bind address, and the host's tracked client roster.

    The host and each client come with ``lab_version``, which decides whether they
    fit, and ``kt_version``, which may differ. A client's ``private`` is False when
    others on the network between can read what is sent.

    ``away`` lists the workers that were connected since the host started and are
    not now, each with ``last_seen`` (seconds since the epoch) and its sessions.

    The route performs no worker round trips, so it is safe for frequent
    deployment-dashboard polling.
    """
    app = request.app
    lab_mode = getattr(app.state, "lab_mode", "standalone")
    out: dict[str, Any] = {
        "mode": lab_mode,
        "lab_bind": (
            getattr(app.state, "lab_bind", None) if lab_mode != "standalone" else None
        ),
        "lab_version": LAB_PROTOCOL_VERSION,
        "kt_version": __version__,
        "clients": [],
        "away": [],
    }
    record = getattr(app.state, "lab_record", None)
    if record is not None:
        out["away"] = record.absent_workers()
    host_engine = getattr(app.state, "lab_host_engine", None)
    if host_engine is None:
        return out

    # Prefer membership metadata for connection timestamps, but retain the
    # legacy alive-client surface when that registry is unavailable.
    membership = getattr(host_engine, "membership", None)
    roster: dict[str, dict[str, Any]] = {}
    if membership is not None and hasattr(membership, "roster"):
        try:
            for node_id, info in membership.roster().items():
                roster[node_id] = {
                    "node_id": node_id,
                    "connected_at": getattr(info, "connected_at", None),
                    "last_seen": getattr(info, "last_seen", None),
                }
        except Exception:
            pass
    else:
        for node_id in host_engine.alive_clients():
            roster[node_id] = {"node_id": node_id}

    if hasattr(host_engine, "client_versions"):
        for node_id, row in roster.items():
            row["lab_version"], row["kt_version"] = host_engine.client_versions(node_id)
        readable = host_engine.unencrypted_clients()
        for node_id, row in roster.items():
            row["private"] = node_id not in readable
    out["clients"] = list(roster.values())
    out["away"] = [one for one in out["away"] if one["node_id"] not in roster]
    out["client_count"] = len(roster)
    return out
