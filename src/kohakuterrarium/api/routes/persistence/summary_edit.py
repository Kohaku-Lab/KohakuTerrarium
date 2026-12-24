"""Edit a session's name, or edit / regenerate its one-line summary.

``PUT /{session_name}/title`` names the session; ``PUT
/{session_name}/summary/text`` stores a hand-written summary (empty text
returns it to automatic writing); ``POST /{session_name}/summary/refresh``
regenerates it now, and says in ``failed`` why the model did not write it. A
live session is changed through its open store and its index row refreshed at
once; a saved file is opened, changed, re-indexed and closed.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.live import SessionNotLiveError, ask_live
from kohakuterrarium.studio.persistence.one_resume import one_resume
from kohakuterrarium.studio.sessions.naming import show_remote_session_as
from kohakuterrarium.studio.sessions.summary.edit import (
    regenerate,
    reindex,
    set_title,
    set_user_summary,
)
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class SummaryTextBody(BaseModel):
    text: str = ""


class TitleBody(BaseModel):
    title: str = ""


async def change_session(
    service: TerrariumService,
    folders: SessionFolders,
    session_name: str,
    live: Callable[[], Awaitable[Any]],
    saved: Callable[[Any], Awaitable[Any]],
    *,
    reads: bool = False,
) -> Any:
    """Change a session through its open store, or its file when it does not run.

    One that is just being resumed is changed once it runs. ``saved`` that only
    ``reads`` leaves the lists as they are.
    """
    path = await asyncio.to_thread(folders.exact, session_name)
    async with one_resume(*(() if path is None else (path,))):
        try:
            return await live()
        except SessionNotLiveError:
            return await _edit_saved(folders, session_name, saved, reads)


async def _edit_saved(
    folders: SessionFolders,
    session_name: str,
    action: Callable[[Any], Awaitable[Any]],
    reads: bool,
) -> Any:
    """Run ``action`` on the store of a saved session and refresh its index row."""
    path = await asyncio.to_thread(folders.exact, session_name)
    if path is None:
        raise HTTPException(404, f"Session not found: {session_name}")
    store = await asyncio.to_thread(SessionStore, path)
    try:
        record = await action(store)
        if not reads:
            await reindex(store)
        return record
    finally:
        await asyncio.to_thread(store.close, update_status=False)


@router.put("/{session_name}/summary/text")
async def put_summary_text(
    session_name: str,
    body: SummaryTextBody,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    record = await change_session(
        service,
        folders,
        session_name,
        lambda: ask_live(service, "sessions.set_summary", session_name, text=body.text),
        lambda store: set_user_summary(store, body.text),
    )
    return {"summary": record}


@router.put("/{session_name}/title")
async def put_title(
    session_name: str,
    body: TitleBody,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Name a session; a running one is renamed live, empty text clears the name."""
    title = " ".join(body.title.split())

    async def saved(store: Any) -> dict:
        answer = await set_title(store, title)
        if title:
            show_remote_session_as(service, session_name, title)
        return answer

    return await change_session(
        service,
        folders,
        session_name,
        lambda: ask_live(service, "sessions.set_title", session_name, title=title),
        saved,
    )


@router.post("/{session_name}/summary/refresh")
async def post_summary_refresh(
    session_name: str,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    record = await change_session(
        service,
        folders,
        session_name,
        lambda: ask_live(service, "sessions.refresh_summary", session_name),
        regenerate,
    )
    failed = record.pop("failed", "")
    return {"summary": record, **({"failed": failed} if failed else {})}
