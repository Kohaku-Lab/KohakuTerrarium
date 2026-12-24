"""The open questions of a session, answered from a list without opening it.

``GET /{session_name}/questions/since`` tells what became of the work its proposals hand
in; ``POST /{session_name}/questions/{question}/decline`` says "no, or not now" to one.
"""

import asyncio
from typing import Any

from fastapi import Depends

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence.summary_edit import change_session
from kohakuterrarium.api.routes.persistence.viewer import session_view
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.studio.persistence.live import ask_live, written_elsewhere
from kohakuterrarium.studio.sessions.questions import decline_saved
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
    path = await asyncio.to_thread(folders.exact, session_name)
    there = path and await asyncio.to_thread(written_elsewhere, service, path)
    if there and there.connected:
        found = await there.ask(service, "sessions.view", view="questions", args={})
        return {"since": found["since"]}

    def merge(parts: list[tuple[str, Any]]) -> dict[str, Any]:
        return {"since": {k: v for _, part in parts for k, v in part["since"].items()}}

    found = await session_view(
        service, folders, session_name, "questions", {}, merge=merge
    )
    return {"since": found["since"]}


@router.post("/{session_name}/questions/{question}/decline")
async def decline_question(
    session_name: str,
    question: str,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """End an open question with "no, or not now"; a session that sleeps is not started."""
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
    return {"declined": question}
