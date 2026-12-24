"""``kt_start``: a session of its own for a piece of work."""

import asyncio
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage.caller import Book, Caller, Outcome, Reach
from kohakuterrarium.studio.manage.catalog import (
    OWN_KIND,
    Startable,
    find_folder,
    find_startable,
)
from kohakuterrarium.studio.manage.send import speak, waits_for
from kohakuterrarium.studio.manage.targets import Targets, saved_file, session_name
from kohakuterrarium.studio.manage.unattended import (
    mark_started,
    started_by,
    ungate,
)
from kohakuterrarium.studio.manage.views import SessionView, meant, sessions
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.owner import record_owner


async def start(
    service: Any,
    reach: Reach,
    caller: Caller,
    book: Book,
    targets: Targets,
    args: dict[str, Any],
    *,
    call_id: str = "",
    worker: str = "",
) -> Outcome:
    """Start or continue a session with a task; one ``call_id`` starts one session."""
    task, title = (str(args.get(key) or "").strip() for key in ("task", "title"))
    if not task or not title:
        raise InvalidRequestError("'task' and 'title' are required")
    if call_id and (known := _started_with(service, call_id)):
        return Outcome(f"This call has already started {known}.")
    kind = str(args.get("with") or "").strip()
    if kind and await _is_saved_session(service, reach, kind):
        view = await targets.bring_back(kind)
        deed = "continued"
    else:
        view = await _new_session(
            service, reach, caller, args, title, kind or worker, call_id
        )
        deed = "started"
    lead = view.lead
    book.follow(view, always=deed == "started")
    said = await speak(service, caller, view, lead, task, kind="kt_start")
    text = f'{view.word} "{title}" {deed} with {lead.name}. '
    if said.held_for:
        text += f"{lead.name} {waits_for(said.held_for)} "
    text += "You are woken when it ends its turn, fails or asks something."
    return Outcome(text, did={"do": deed, "session": view.word, "title": title})


async def _is_saved_session(service: Any, reach: Reach, name: str) -> bool:
    if any(view.is_called(name) for view in await sessions(service)):
        return True
    return await saved_file(reach, name) is not None


async def _new_session(
    service: Any,
    reach: Reach,
    caller: Caller,
    args: dict[str, Any],
    title: str,
    kind: str,
    call_id: str,
) -> SessionView:
    wanted = Startable("worker", str(OWN_KIND), False)
    if kind:
        wanted = await asyncio.to_thread(find_startable, kind, reach)
    project = str(args.get("project") or "").strip()
    folder = reach.folder or None
    if project:
        folder = await asyncio.to_thread(find_folder, project, reach)
    begin = lifecycle.start_terrarium if wanted.is_team else lifecycle.start_creature
    session = await begin(
        service,
        config_path=wanted.ref,
        pwd=folder,
        llm=str(args.get("model") or "").strip() or None,
        name=title,
        watched=False,
    )
    store = as_engine(service)._session_stores.get(session.session_id)
    if store is not None:
        await mark_started(store, caller.kind, caller.id, call_id, name=caller.name)
        await ungate(service, session.session_id)
    await record_owner(service, session, reach.owner)
    views = await sessions(service, only=[session.session_id])
    return meant(views, session.session_id)


def _started_with(service: Any, call_id: str) -> str:
    for session_id, store in as_engine(service)._session_stores.items():
        if started_by(store).get("call") == call_id:
            return session_name(service, session_id)
    return ""


__all__ = ["start"]
