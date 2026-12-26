"""The open questions of a session, answered from a list without opening it.

``GET /{session_name}/questions/since`` tells what became of the work its proposals hand
in; ``POST /{session_name}/questions/{question}/decline`` says "no, or not now" to one,
``.../answer`` answers it.
"""

import asyncio
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException, Request

from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.caller.work_folders import WorkFolders, get_work_folders
from kohakuterrarium.api.deps import (
    get_command_authority,
    get_present_service,
    get_service,
    get_service_factory,
)
from kohakuterrarium.api.managers.answers import AnswerBody
from kohakuterrarium.api.routes.persistence.resume.resume import resume_session
from kohakuterrarium.api.routes.persistence.saved_parts import (
    member_files_or_404,
    read_part,
)
from kohakuterrarium.api.routes.persistence.summary_edit import change_session
from kohakuterrarium.api.routing import Router
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.modules.output.questions.model import NO
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.attach.asked_away import answer_away, find_asked_away
from kohakuterrarium.studio.node.sessions.news import tell_asked
from kohakuterrarium.studio.node.sessions.open_store import SessionNotLiveError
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
        await answer_away(service, away, authority, UIReply(question, NO))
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


class GivenAnswer(AnswerBody):
    """``ts``: when it was given; the same one sent again counts as that one."""

    ts: float


@router.post("/{session_name}/questions/{question}/answer")
async def answer_question(
    session_name: str,
    question: str,
    body: GivenAnswer,
    request: Request,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
    authority: CommandAuthority = Depends(get_command_authority),
    service_factory: Callable[[], TerrariumService] = Depends(get_service_factory),
    present: TerrariumService | None = Depends(get_present_service),
    work: WorkFolders = Depends(get_work_folders),
) -> dict[str, Any]:
    """Answer an open question from where its session is not shown; one that sleeps is
    resumed for it.

    ``status``: ``accepted``; ``over`` when it was answered or replaced before; ``held``
    until its ``machine`` is back; ``open`` when the user has to open KT for it: the session
    needs a decision to resume, or runs in another server that does not answer.
    """
    if away := await find_asked_away(service, question):
        reply = UIReply(question, body.action, body.values, timestamp=body.ts)
        await answer_away(service, away, authority, reply)
        tell_asked(service)
        return {"status": "held", "machine": away.node}
    path = await asyncio.to_thread(folders.exact, session_name)
    there = path and await asyncio.to_thread(written_elsewhere, service, path)
    operation = "sessions.answer_question"
    given = {"question": question, **body.model_dump()}
    if there:
        if not there.connected:
            return {"status": "open"}
        counts = await there.ask(service, operation, **given)
        return {"status": "accepted" if counts else "over"}
    try:
        counts = await ask_live(service, operation, session_name, **given)
    except SessionNotLiveError:
        if path is None:
            raise HTTPException(404, f"No session is called {session_name!r}")
        if not await asyncio.to_thread(_still_asks, path, question):
            return {"status": "over"}
        try:
            await resume_session(
                session_name,
                request,
                folders=folders,
                service_factory=service_factory,
                present=present,
                work=work,
            )
        except HTTPException as exc:
            if exc.status_code == 409:
                return {"status": "open"}
            raise
        counts = await ask_live(service_factory(), operation, session_name, **given)
    return {"status": "accepted" if counts else "over"}


def _still_asks(path: Path, question: str) -> bool:
    """Whether a session that does not run has the question open. Blocking."""
    store = SessionStore.open_to_read(path)
    try:
        noted = store.open_questions_noted().values()
        return any(row["id"] == question for rows in noted for row in rows)
    finally:
        store.close(update_status=False)
