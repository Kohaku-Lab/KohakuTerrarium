"""What a page reads of the session files when it begins, in one answer.

Mounted at ``/api/sidebar``. The open conversations, the projects and the latest saved
sessions come from one look at the files; each is like what its own route gives.
"""

from fastapi import Depends, Request

from kohakuterrarium.api.answers.json_response import json_response
from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routes.persistence.lists.open_sessions import (
    refreshed_open_list,
)
from kohakuterrarium.api.routes.persistence.saved import saved_rows
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import ProjectsFileError
from kohakuterrarium.studio.persistence import projects
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.file.look import one_look

router = Router()


@router.get("")
async def read_sidebar(
    request: Request,
    recent: int = 12,
    folders: SessionFolders = Depends(get_session_folders),
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
):
    """``{open, projects, recent}``.

    ``open`` is what ``/api/sessions/open?since=`` answers, ``projects`` what
    ``/api/projects`` does, or null when that has an error to tell, and ``recent`` the
    ``recent`` latest rows of ``/api/sessions``, without those that Gems live
    in, those of Studio and those the user put away.
    """
    user_id = user.id if user is not None else None
    with one_look():
        opened = (
            await refreshed_open_list(service, folders, user_id, app=request.app)
        ).since("")
        live = projects.live_locations(opened["rows"])
        listed = await run_in_persistence_executor(_projects, folders, user_id, live)
        latest = await saved_rows(
            request.app,
            service,
            folders,
            user_id,
            limit=recent,
            of_gems=False,
            running={row["saved_name"] for row in opened["rows"] if row["is_live"]},
        )
    return await json_response({"open": opened, "projects": listed, "recent": latest})


def _projects(folders: SessionFolders, user_id: int | None, live: list) -> dict | None:
    try:
        return projects.list_projects(folders.index(), user_id=user_id, live=live)
    except ProjectsFileError:
        return None


__all__ = ["router"]
