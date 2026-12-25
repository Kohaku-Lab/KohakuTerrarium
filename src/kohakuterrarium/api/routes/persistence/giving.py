"""Give another person of this server a copy of a session.

A pearl by itself is given in :mod:`kohakuterrarium.api.routes.persistence.pearls`.
"""

from dataclasses import replace

from fastapi import Depends, HTTPException, Request

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.dependencies import get_current_user
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.given.receiver import (
    GiveAnswer,
    GiveLook,
    GiveRequest,
    answer,
    folders_of,
    reach_of,
    receiver_of,
    tell,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred

files_along_session = deferred(
    "kohakuterrarium.studio.sessions.giving.along:files_along_session"
)
give_session = deferred("kohakuterrarium.studio.persistence.giving.copies:give_session")

router = Router()


@router.get("/{session_name}/give", dependencies=[Depends(get_current_user)])
async def look_before_giving(
    session_name: str,
    folders: SessionFolders = Depends(get_session_folders),
    service: TerrariumService = Depends(get_service),
    paths: HostPaths = Depends(get_host_paths),
) -> GiveLook:
    """What a copy of the session would bring from ``outside`` its working folders."""
    path = await run_in_io_executor(folders.exact, session_name)
    if path is None:
        raise HTTPException(404, f"Session not found: {session_name}")
    reach = reach_of(paths)
    along = await files_along_session(service, path, reach, only_look=True)
    return GiveLook(outside=along.outside)


@router.post("/{session_name}/give", status_code=201)
async def give_session_copy(
    session_name: str,
    body: GiveRequest,
    request: Request,
    user: User = Depends(get_current_user),
    folders: SessionFolders = Depends(get_session_folders),
    service: TerrariumService = Depends(get_service),
    paths: HostPaths = Depends(get_host_paths),
) -> GiveAnswer:
    """Copy the session as it is now into the history of the person ``to``, and tell them.

    It has the whole conversation with its pictures and files, and is theirs alone:
    neither sees what the other does with it. What the giver wrote has their name. The
    files of its working folder stay, but for the pictures that its answers and pearls
    show; ``pictures`` names those its pearls go without, ``away`` the machine that has
    more and is not connected, and ``left`` the parts of its creatures whose code stayed.
    404 when nobody is called ``to``.
    """
    path = await run_in_io_executor(folders.exact, session_name)
    if path is None:
        raise HTTPException(404, f"Session not found: {session_name}")
    person = await receiver_of(body.to)
    along = await files_along_session(service, path, reach_of(paths))

    def give() -> GiveAnswer:
        into = folders_of(person, user)
        coming = {"files": along.files, "places": along.places}
        made = give_session(path, into, user.username, **coming)
        made = replace(made, pictures=tuple(along.missing), away=along.away)
        tell(person, made, user.username)
        return answer(person, made)

    made = await run_in_io_executor(give)
    request.app.state.push.wake(person.id)
    return made


__all__ = ["router"]
