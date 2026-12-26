"""Expose a deployment-oriented snapshot of lab mode and client membership.

Unlike node-management routes, this endpoint returns an empty standalone
snapshot instead of 404 so deployment dashboards can represent a single-host
installation without a separate error path. A machine that is away is told also while
no other may join.
"""

from typing import Any

from fastapi import Depends, Request

from kohakuterrarium import __version__
from kohakuterrarium.api.machines.workers import has_workers
from kohakuterrarium.api.routes.machines.clients import workers_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.laboratory._internal.protocol import (
    LAB_PROTOCOL_VERSION,
    stays_off,
)
from kohakuterrarium.terrarium.multi_node.record import record_of

router = Router()


@router.get("/status")
async def lab_status(
    request: Request, service: Any = Depends(workers_service)
) -> dict[str, Any]:
    """Return lab mode, bind address, and the workers of the caller or ``account``.

    The host and each client come with ``lab_version``, which decides whether they
    fit, and ``kt_version``, which may differ. A client's ``private`` is False when
    others on the network between can read what is sent, and ``clock_ahead`` tells how many
    seconds its clock is ahead of the one here, 0 when it is right. One that does not
    ``stays_off`` is too old for that: disconnected, it connects again by itself.

    ``away`` lists the workers that were connected and are not now; of those before
    this host started, the ones with open sessions. Each has ``last_seen`` (seconds
    since the epoch), its sessions, as ``removed`` those whose creatures it removes once it is back, and its other
    ``creatures`` with what it does to each then (``stop``, ``kill``, ``pause`` or "").

    ``returning`` lists the connected workers with sessions that ran there and are still
    being brought back. ``going_on`` are the ids of teams that run on without the machine
    of their first part, which has the same id among its sessions. ``newer`` lists the
    machines that could not join because their laboratory is newer than the one of this
    host, which has to be updated first. ``disconnected`` lists those the user
    disconnected ``at`` a time, which stay off, and ``unlisted`` names those that are not to
    be in a list of machines until they connect again.

    The route performs no worker round trips, so it is safe for frequent
    deployment-dashboard polling.
    """
    state = request.app.state
    lab_mode = getattr(state, "lab_mode", "standalone")
    out: dict[str, Any] = {
        "mode": lab_mode,
        "lab_bind": state.lab_bind if lab_mode != "standalone" else None,
        "lab_version": LAB_PROTOCOL_VERSION,
        "kt_version": __version__,
        "clients": [],
        "away": [],
        "returning": [],
        "going_on": [],
        "newer": [],
        "disconnected": [],
        "unlisted": [],
    }
    if not has_workers(state, service):
        return out
    host = service.host
    readable = host.unencrypted_clients()
    for node_id in sorted(host.alive_clients()):
        lab_version, kt_version = host.client_versions(node_id)
        out["clients"].append(
            {
                "node_id": node_id,
                "lab_version": lab_version,
                "kt_version": kt_version,
                "private": node_id not in readable,
                "clock_ahead": round(host.clock_ahead(node_id)),
                "stays_off": stays_off(lab_version),
            }
        )
    connected = {row["node_id"] for row in out["clients"]}
    out["away"] = [
        one
        for one in record_of(service).absent_workers()
        if one["node_id"] not in connected
    ]
    out["returning"] = [
        {"node_id": node_id, "sessions": sessions}
        for node_id in sorted(connected)
        if (sessions := record_of(service).returning(service, node_id))
    ]
    out["going_on"] = sorted(record_of(service).going_on(service))
    out["newer"] = [
        {"node_id": name, "kt_version": version}
        for name, version in sorted(host.newer_machines().items())
    ]
    out["disconnected"] = [
        {"node_id": name, "at": at}
        for name, at in sorted(host.parted.since().items())
        if name not in connected
    ]
    out["unlisted"] = sorted(host.unlisted.since().keys() - connected)
    out["client_count"] = len(connected)
    return out
