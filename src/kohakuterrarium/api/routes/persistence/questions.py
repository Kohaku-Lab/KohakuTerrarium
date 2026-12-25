"""The open questions of a session, answered from a list without opening it.

``GET /{session_name}/questions/since`` tells what became of the work its proposals hand
in; ``POST /{session_name}/questions/{question}/decline`` says "no, or not now" to one.
"""

import asyncio
from functools import partial
from typing import Any

from fastapi import Depends

from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_command_authority, get_service
from kohakuterrarium.api.routes.persistence.saved_parts import (
    member_files_or_404,
    read_part,
)
from kohakuterrarium.api.routes.persistence.summary_edit import change_session
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.attach.asked_away import decline_away, find_asked_away
from kohakuterrarium.studio.node.sessions.news import tell_asked
from kohakuterrarium.studio.persistence.live import ask_live, written_elsewhere
from kohakuterrarium.studio.sessions.questions import decline_saved, since_asked_at
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


@router.get("/{session_name}/questions/since")
async def questions_since(
    session_name: str,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """By the id of an open proposal ``{"in": branch}`` or ``{"gone": name}``.

    One of a machine that is away tells nothing.
    """
    operation = "sessions.questions_since"
    path = await asyncio.to_thread(folders.exact, session_name)
    there = path and await asyncio.to_thread(written_elsewhere, service, path)
    if there and there.connected:
        return {"since": await there.ask(service, operation)}
    members = await member_files_or_404(session_name, service, folders)
    parts = [
        await read_part(
            service, name, operation, {}, file, partial(since_asked_at, file)
        )
        for name, file in members
    ]
    return {"since": {key: one for part in parts for key, one in part.items()}}


@router.post("/{session_name}/questions/{question}/decline")
async def decline_question(
    session_name: str,
    question: str,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
    authority: CommandAuthority = Depends(get_command_authority),
) -> dict[str, Any]:
    """End an open question with "no, or not now"; a session that sleeps is not started.

    One of a machine that is away hears it when it is back.
    """
    if away := await find_asked_away(service, question):
        await decline_away(service, away, authority)
        return {"declined": question}
    path = await asyncio.to_thread(folders.exact, session_name)
    there = path and await asyncio.to_thread(written_elsewhere, service, path)
    operation = "sessions.decline_question"
    if there:
        await there.ask(service, operation, question=question)
    else:
        await change_session(
            service,
            folders,
            session_name,
            lambda: ask_live(service, operation, session_name, question=question),
            lambda store: decline_saved(store, question),
        )
    # A session that sleeps has no engine to tell of it.
    tell_asked(service)
    return {"declined": question}
