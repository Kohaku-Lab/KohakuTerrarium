"""Give another person of this server a copy of a session.

A pearl by itself is given in :mod:`kohakuterrarium.api.routes.persistence.pearls`.
"""

from dataclasses import replace
from functools import partial

from fastapi import Depends, HTTPException

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.dependencies import get_current_user
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.conversation_media import (
    ConversationMedia,
    get_conversation_media,
)
from kohakuterrarium.api.given.receiver import (
    GiveAnswer,
    GiveRequest,
    answer,
    folders_of,
    receiver_of,
    tell,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.utils.deferred import deferred

give_session = deferred("kohakuterrarium.studio.persistence.giving.copies:give_session")

shown_in_session = deferred(
    "kohakuterrarium.studio.sessions.pearls.shown:shown_in_session"
)

router = Router()


@router.post("/{session_name}/give", status_code=201)
async def give_session_copy(
    session_name: str,
    body: GiveRequest,
    user: User = Depends(get_current_user),
    folders: SessionFolders = Depends(get_session_folders),
    media: ConversationMedia = Depends(get_conversation_media),
) -> GiveAnswer:
    """Copy the session as it is now into the history of the person ``to``, and tell them.

    It has the whole conversation with its pictures and files, and is theirs alone:
    neither sees what the other does with it. What the giver wrote has their name. The
    files of its working folder stay, but for the pictures that its pearls show;
    ``pictures`` names those it goes without, and ``left`` the parts of its creatures
    whose code stayed there. 404 when nobody is called ``to``.
    """
    path = await run_in_io_executor(folders.exact, session_name)
    if path is None:
        raise HTTPException(404, f"Session not found: {session_name}")
    person = await receiver_of(body.to)
    shown = await shown_in_session(path, partial(media.find_in_folder, session_name))

    def give() -> GiveAnswer:
        into = folders_of(person, user)
        made = give_session(path, into, user.username, files=shown.files)
        made = replace(made, pictures=shown.missing)
        tell(person, made, user.username)
        return answer(person, made)

    return await run_in_io_executor(give)


__all__ = ["router"]
