"""Give another person of this server a copy of a session.

A pearl by itself is given in :mod:`kohakuterrarium.api.routes.persistence.pearls`.
"""

from fastapi import Depends, HTTPException, Request

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.dependencies import get_current_user
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.receiver import GiveRequest, reach_of, receiver_of
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred

files_along_session = deferred(
    "kohakuterrarium.studio.sessions.giving.along:files_along_session"
)
give_session = deferred("kohakuterrarium.studio.persistence.giving:give_session")

router = Router()


@router.post("/{session_name}/give", status_code=201)
async def give_session_copy(
    session_name: str,
    body: GiveRequest,
    request: Request,
    user: User = Depends(get_current_user),
    folders: SessionFolders = Depends(get_session_folders),
    service: TerrariumService = Depends(get_service),
    paths: HostPaths = Depends(get_host_paths),
) -> dict[str, str]:
    """Copy the session as it is now into the history of the person ``to``.

    It has the whole conversation with its pictures and files, and is theirs alone:
    neither sees what the other does with it. The pictures it shows from the folder it
    worked in go along, but for those on the machine that ``away`` in the answer names,
    "" for none. ``to`` is how they write their name; 404 when nobody has it.
    """
    path = await run_in_io_executor(folders.exact, session_name)
    if path is None:
        raise HTTPException(404, f"Session not found: {session_name}")
    receiver = await receiver_of(request, body.to)
    along = await files_along_session(service, path, reach_of(paths))
    works_in = receiver.works_in
    await run_in_io_executor(
        give_session, path, receiver.folder, user.username, works_in, along.files
    )
    await receiver.look()
    return {"to": receiver.user.username, "away": along.away}


__all__ = ["router"]
