"""Whether the saved sessions of the workers still run, as their machines say."""

from typing import Any

from kohakuterrarium.api.answers.errors import said_in_all
from kohakuterrarium.api.routes.persistence.resume.absent import missed_sessions
from kohakuterrarium.session import run_state
from kohakuterrarium.studio.persistence.session_index.folding import (
    PARTS,
    judge,
    with_stop_reasons,
)
from kohakuterrarium.studio.persistence.teams.teams import Part
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions.live.auto_resume import auto_resume_enabled
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.routing import graph_homes


def judge_worker_rows(rows: list[dict[str, Any]], service: Any, mirror: Any) -> None:
    """Settle the ``stop_reason`` of listed sessions that were left as ``away``.

    A session a connected worker names is live; one it does not name ended without
    being stopped, and may be on its way back. Until a worker that joined said what it
    runs, its sessions are away; one that failed to come back says why in
    ``return_failed``. ``mirror`` tells the file of each
    running session. A row of a team is settled by its parts.
    """
    every = [one for row in rows for one in (row, *(row.get(PARTS) or ()))]
    open_ends = (run_state.STOP_AWAY, run_state.STOP_CRASH)
    if mirror is None or not any(row.get("stop_reason") in open_ends for row in every):
        return
    record = record_of(service)
    listed = record.listed
    # It is back, and did not say yet what it runs.
    greeted = record.joining - listed
    returns = record.returns
    settling = returns.settling if auto_resume_enabled() else ()
    due = {(n, one) for n in settling for one in returns.still_coming(n)}
    coming = {
        (node, normalize_session_stem(mirror.path_of(graph_id)))
        for node, graph_id in returns.coming | due
    }
    failed = {
        (node, normalize_session_stem(mirror.path_of(graph_id))): why
        for (node, graph_id), why in missed_sessions(service).items()
    }
    running = {
        (node, normalize_session_stem(mirror.path_of(graph_id)))
        for graph_id, node in graph_homes(service).items()
    }
    for row in every:
        # A team stands as its leading part does.
        node = (row.get(PARTS) or (row,))[0].get("node_id")
        place = (node, row.get("name"))
        if row.get("stop_reason") == run_state.STOP_AWAY and node in listed:
            row["stop_reason"] = None if place in running else run_state.STOP_CRASH
        elif row.get("stop_reason") == run_state.STOP_CRASH and node in greeted:
            row["stop_reason"] = run_state.STOP_AWAY
        if row.get("stop_reason") not in open_ends:
            continue
        if place in coming and node in listed:
            row["stop_reason"] = run_state.STOP_COMING
        if place in failed:
            why = failed[place]
            row["return_failed"] = why.told() | {"said": said_in_all(why.error)}
    for row in rows:
        judge(row)


def standing(
    metas: list[tuple[Part, dict[str, Any]]], live: set[str], service: Any
) -> dict[str, Any]:
    """``lifecycle`` and ``stop_reason`` of a saved session, as the list says them.

    ``metas`` are the metadata of its parts, the leading one first, ``live`` the names
    of those that a node runs now.
    """
    for part, meta in metas:
        if part.name in live:
            running = {**run_state.read_lifecycle(meta), "live": True}
            return {"lifecycle": running, "stop_reason": None}
    parts = [
        {
            **meta,
            "name": part.name,
            "node_id": meta.get("on_node") or part.node,
            "lifecycle": run_state.read_lifecycle(meta),
        }
        for part, meta in metas
    ]
    row = with_stop_reasons({**parts[0], PARTS: parts})
    judge_worker_rows([row], service, getattr(service, "mirror", None))
    return {key: row[key] for key in ("lifecycle", "stop_reason")}


__all__ = ["judge_worker_rows", "standing"]
