"""Edit a session's name, or edit / regenerate its one-line summary.

``PUT /{session_name}/title`` names the session; ``PUT
/{session_name}/summary/text`` stores a hand-written summary (empty text
returns it to automatic writing); ``POST /{session_name}/summary/refresh``
regenerates it now, and says in ``failed`` why the model did not write it. A
live session is changed through its open store and its index row refreshed at
once; a saved file is opened, changed, re-indexed and closed. One that another
machine writes is changed there too.
"""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.live import (
    Elsewhere,
    SessionNotLiveError,
    ask_live,
    written_elsewhere,
)
from kohakuterrarium.studio.persistence.one_resume import one_resume
from kohakuterrarium.studio.sessions.naming import name_team, show_remote_session_as
from kohakuterrarium.studio.sessions.summary.edit import (
    regenerate,
    reindex,
    set_title,
    set_user_summary,
)
from kohakuterrarium.studio.sessions.summary.record import copy_summary
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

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
    elsewhere: Callable[[Elsewhere], Awaitable[Any]] | None = None,
) -> Any:
    """Change a session through its open store, or its file when it does not run.

    One that is just being resumed is changed once it runs. One that another machine
    writes is changed in its copy here and, by ``elsewhere``, at that machine.
    """
    path = await asyncio.to_thread(folders.exact, session_name)
    async with one_resume(*(() if path is None else (path,))):
        try:
            return await live()
        except SessionNotLiveError:
            if elsewhere is not None and path is not None:
                await _edit_elsewhere(service, path, elsewhere)
            return await _edit_saved(folders, session_name, saved)


async def _edit_elsewhere(
    service: TerrariumService, path: Path, action: Callable[[Elsewhere], Awaitable[Any]]
) -> None:
    there = await asyncio.to_thread(written_elsewhere, service, path)
    if there is None or not there.connected:
        return
    try:
        await action(there)
    except Exception as exc:  # noqa: BLE001 - its copy here is changed all the same
        logger.warning("Not changed at its machine", node=there.node, error=str(exc))


async def _edit_saved(
    folders: SessionFolders,
    session_name: str,
    action: Callable[[Any], Awaitable[Any]],
) -> Any:
    """Run ``action`` on the store of a saved session and refresh its index row."""
    path = await asyncio.to_thread(folders.exact, session_name)
    if path is None:
        raise HTTPException(404, f"Session not found: {session_name}")
    store = await asyncio.to_thread(SessionStore, path)
    try:
        record = await action(store)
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
        lambda there: there.ask(service, "sessions.set_summary", text=body.text),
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
    named = session_name

    async def live() -> dict:
        nonlocal named
        asked = {"name": session_name, "title": title}
        answer = await ask_live(service, "sessions.set_title", **asked)
        named = answer.pop("session_id")
        return answer

    async def at_machine(there: Elsewhere) -> None:
        nonlocal named
        named = there.graph_id
        await there.ask(service, "sessions.set_title", title=title)

    async def saved(store: Any) -> dict:
        answer = await set_title(store, title)
        if title:
            show_remote_session_as(service, session_name, title)
        return answer

    answer = await change_session(
        service, folders, session_name, live, saved, at_machine
    )
    if title:
        await name_team(service, named, title)
    return answer


@router.post("/{session_name}/summary/refresh")
async def post_summary_refresh(
    session_name: str,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    there: dict[str, Any] = {}

    async def at_machine(machine: Elsewhere) -> None:
        there.update(await machine.ask(service, "sessions.refresh_summary"))

    async def saved(store: Any) -> dict:
        if not there:
            return await regenerate(store)
        await store.run(copy_summary, store, there)
        return there

    record = await change_session(
        service,
        folders,
        session_name,
        lambda: ask_live(service, "sessions.refresh_summary", session_name),
        saved,
        at_machine,
    )
    failed = record.pop("failed", "")
    return {"summary": record, **({"failed": failed} if failed else {})}
