"""The boot restore's state: what came back, what failed, Retry and Dismiss.

``GET /api/sessions/restore-state`` lists the live-session rows with their
last outcome, and the sessions of workers that did not come back; ``POST .../retry``
resumes one failed row now; ``POST .../dismiss`` drops a row so it is not restored again.
"""

import asyncio
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel

from kohakuterrarium.api.auth.dependencies import get_auth_config
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.auth.nodes.scopes import user_id_for_session_dir
from kohakuterrarium.api.restore.boot import folder_refusal, service_resolver
from kohakuterrarium.api.deps import get_present_service
from kohakuterrarium.api.answers.errors import said_in_all
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.routes.persistence.lists.coming_rows import (
    is_back,
    is_restoring,
)
from kohakuterrarium.api.routes.persistence.resume.absent import (
    leave_to_user,
    missed_sessions,
    try_now,
)
from kohakuterrarium.api.routes.persistence.resume.coordinator import (
    detachable,
    resume_coordinator,
)
from kohakuterrarium.studio.node.sessions.here import ask_here, directory_of
from kohakuterrarium.studio.persistence.files.known_as import known_as
from kohakuterrarium.studio.persistence.viewer.paths import listing_folder
from kohakuterrarium.studio.sessions.live import live_sessions, path_key
from kohakuterrarium.studio.sessions.live.auto_resume import auto_resume_enabled
from kohakuterrarium.studio.sessions.live.restore import restore_row
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.away.returns import Place

router = Router()


class RestoreTarget(BaseModel):
    path: str


def shown_paths(
    request: Request,
    paths: HostPaths = Depends(get_host_paths),
    folders: SessionFolders = Depends(get_session_folders),
) -> Callable[[str], bool]:
    """Dependency: whether a session file is one the caller may be told of.

    Without accounts the sessions of an account wait for the accounts.
    """
    accounts = get_auth_config(request).multi_user_enabled

    def shown(path: str) -> bool:
        if paths.refuses(path):
            return False
        if accounts:
            return folders.holds(path)
        return user_id_for_session_dir(listing_folder(path))[1] is None

    return shown


def _row_view(row: dict) -> dict:
    """A row for the page; one that failed has its reason and the title of its session."""
    failed = row.get("failed")
    about = {}
    if failed:
        title = known_as(Path(row.get("path") or ""))["title"]
        about = {"said": said_in_all(failed), "title": title}
    return about | {
        "path": row.get("path"),
        "session_id": row.get("session_id"),
        "failed": failed,
        "restored_this_boot": is_back(row),
        "added_at": row.get("added_at"),
    }


def _rows_of_host(shown: Callable[[str], bool]) -> list[dict]:
    """The rows of this process that the caller may see (requires blocking)."""
    rows = live_sessions().rows()
    return [_row_view(row) for row in rows if shown(row.get("path") or "")]


def failed_on_workers(service: Any) -> list[dict]:
    """The rows of the sessions that did not come back to a machine or their team."""
    if service is None:
        return []
    return [
        {
            "path": why.path,
            "session_id": graph_id,
            "failed": why.error,
            "said": said_in_all(why.error),
            "restored_this_boot": False,
            "added_at": why.at,
            "node_id": node,
            "names": [one.name for one in why.creatures],
            "again_at": why.again_at,
        }
        for (node, graph_id), why in sorted(missed_sessions(service).items())
    ]


def _on_a_worker(service: Any, path: str) -> Place | None:
    """Where the session of a failed row of :func:`failed_on_workers` ran."""
    failed = {} if service is None else missed_sessions(service)
    return next(
        (at for at, why in failed.items() if path_key(why.path) == path_key(path)), None
    )


@router.get("/restore-state")
async def restore_state(
    request: Request,
    shown: Callable[[str], bool] = Depends(shown_paths),
    service: Any = Depends(get_present_service),
) -> dict:
    missed = failed_on_workers(service)
    known = {path_key(row["path"]) for row in missed}
    here = await asyncio.to_thread(_rows_of_host, shown)
    return {
        "enabled": auto_resume_enabled(),
        "running": is_restoring(request.app),
        "outcomes": [
            outcome
            for outcome in getattr(request.app.state, "restore_outcomes", []) or []
            if shown(outcome.get("path") or "")
        ],
        "rows": [
            *(row for row in here if path_key(row["path"] or "") not in known),
            *missed,
        ],
    }


@router.post("/restore-state/retry")
@detachable
async def retry_restore(
    target: RestoreTarget,
    request: Request,
    shown: Callable[[str], bool] = Depends(shown_paths),
    service: Any = Depends(get_present_service),
) -> dict:
    """Resume one row again; requests for a row already being retried share it."""
    _must_be_shown(shown, target.path)

    async def retry() -> dict:
        if (place := _on_a_worker(service, target.path)) is None:
            return await _retry_restore(target, request)
        why = await try_now(service, place)
        if place in record_of(service).returns.given_up:
            return {"path": target.path, "status": "dismissed"}
        if why is None:
            return {"path": target.path, "status": "restored", "session_id": place[1]}
        return {"path": target.path, "status": "failed", "error": why.error}

    outcome = await resume_coordinator.run(f"restore:{path_key(target.path)}", retry)
    said = said_in_all(outcome.get("error") or "")
    return outcome | ({"said": said} if said else {})


def _must_be_shown(shown: Callable[[str], bool], path: str) -> None:
    if not shown(path):
        raise HTTPException(status_code=404, detail="no live-session row for that path")


async def _retry_restore(target: RestoreTarget, request: Request) -> dict:
    registry = live_sessions()
    row = registry.get(target.path)
    if row is None:
        raise HTTPException(status_code=404, detail="no live-session row for that path")
    service = service_resolver(request.app)(row.get("session_dir") or "")
    if service is None:
        raise HTTPException(
            status_code=409, detail="this server does not host that session"
        )
    if directory_of(service) is not None:
        outcome = await ask_here(service, "sessions.bring_one_back", path=target.path)
    else:
        outcome = await restore_row(
            service, row, refusal_for=partial(folder_refusal, request.app)
        )
    outcomes = [
        o
        for o in getattr(request.app.state, "restore_outcomes", []) or []
        if path_key(o.get("path") or "") != path_key(target.path)
    ]
    request.app.state.restore_outcomes = [*outcomes, outcome]
    return outcome


@router.post("/restore-state/dismiss")
async def dismiss_restore(
    target: RestoreTarget,
    shown: Callable[[str], bool] = Depends(shown_paths),
    service: Any = Depends(get_present_service),
) -> dict:
    _must_be_shown(shown, target.path)
    if (place := _on_a_worker(service, target.path)) is not None:
        leave_to_user(service, place)
        return {"removed": True}
    return {"removed": live_sessions().remove(target.path)}
