"""Several saved sessions deleted in one go, after one question."""

from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routes.persistence.projects_call import user_id_of
from kohakuterrarium.api.routes.persistence.resume.coordinator import detachable
from kohakuterrarium.api.routes.persistence.saved import delete_named, session_names
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.sessions.deleting import describe_several, shared_after
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import report_progress

logger = get_logger(__name__)

router = Router()


class SeveralRequest(BaseModel):
    """The rows of the session list that are meant, each by its name."""

    names: list[str]


class DeleteSeveralRequest(SeveralRequest):
    """``artifacts`` deletes their pictures, videos and other files too."""

    artifacts: bool = False


async def _teams(
    names: list[str], service: Any, folders: SessionFolders
) -> dict[str, tuple[list[str], Path]]:
    """The sessions each row stands for, and their folder; a row that is gone has none."""
    found = {}
    for name in dict.fromkeys(names):
        folder = await run_in_persistence_executor(folders.folder_of, name)
        try:
            members = await session_names(name, True, folder, service, folders)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            members = [name]
        found[name] = members, folder
    return found


@router.post("/deletion")
async def describe_deletions(
    req: SeveralRequest,
    service: Any = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
):
    """What deleting these sessions concerns, each with its parts on all machines."""
    teams = await _teams(req.names, service, folders)
    return await describe_several(
        service, list(teams.values()), run=run_in_persistence_executor
    )


@router.post("/delete")
@detachable
async def delete_sessions(
    req: DeleteSeveralRequest,
    service: Any = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
    user: User | None = Depends(get_optional_user),
):
    """Delete these sessions one after the other, as ``DELETE /{session_name}`` does.

    One that cannot be deleted does not stop the others: ``deleted`` has the names of
    those that are gone and ``failed`` the others, each with its ``error``.
    """
    teams = await _teams(req.names, service, folders)
    shared: list[bool | None] = [None] * len(teams)
    if req.artifacts:
        shared = await run_in_persistence_executor(shared_after, list(teams.values()))
    done, failed = [], []
    for (name, (members, folder)), kept in zip(teams.items(), shared, strict=True):
        report_progress("deleting", len(done) + len(failed), len(teams))
        try:
            done.append(
                await delete_named(
                    name,
                    members,
                    folder,
                    service,
                    req.artifacts,
                    kept,
                    user_id=user_id_of(user),
                )
            )
        except HTTPException as exc:
            if exc.status_code == 404:
                # Somebody else deleted it meanwhile.
                done.append({"name": name})
                continue
            failed.append({"name": name, "error": str(exc.detail)})
        except Exception as exc:  # noqa: BLE001 - told with its name
            logger.warning("a session was not deleted", session=name, error=str(exc))
            failed.append({"name": name, "error": str(exc)})
    told = {one.get("artifacts") for one in done}
    waiting = [one["node"] for one in done if one.get("node_waits")]
    return {
        "deleted": [one["name"] for one in done],
        "failed": failed,
        "artifacts": next((one for one in ("kept", "deleted") if one in told), "none"),
        "desks_left": sum(one.get("desks_left", 0) for one in done),
        "node": ", ".join(dict.fromkeys(waiting)),
        "node_waits": bool(waiting),
    }
