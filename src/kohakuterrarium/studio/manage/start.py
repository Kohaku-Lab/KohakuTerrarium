"""``kt_start``: a session of its own for a piece of work."""

import asyncio
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage.afar import link
from kohakuterrarium.studio.manage.caller import Book, Caller, Outcome, Reach
from kohakuterrarium.studio.manage.catalog import (
    WORKER_KIND,
    Startable,
    find_folder,
    find_startable,
)
from kohakuterrarium.studio.manage.change.whole import move, named_machine
from kohakuterrarium.studio.manage.know.settings.entry import Here
from kohakuterrarium.studio.manage.send import speak, waits_for
from kohakuterrarium.studio.manage.targets import Targets, saved_file
from kohakuterrarium.studio.manage.unattended import (
    mark_of,
    mark_started,
    ungate,
)
from kohakuterrarium.studio.manage.views import (
    SessionView,
    meant,
    places_elsewhere,
    sessions,
)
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
    if not task:
        raise InvalidRequestError("'task' is required")
    views = await sessions(service)
    for view in views if call_id else ():
        if view.started_by.get("call") == call_id:
            return Outcome(f"This call has already started {view.word}.")
    kind = str(args.get("with") or "").strip()
    if kind and await _is_saved_session(reach, views, kind):
        if machine := str(args.get("machine") or "").strip():
            await _move(service, reach, caller, views, kind, machine, args)
        view = await targets.bring_back(kind)
        deed, installed = "continued", []
        title = view.title or title
    elif not title:
        raise InvalidRequestError("'title' is required for a new session")
    else:
        view, installed = await _new_session(
            service, reach, caller, args, title, kind or worker, call_id
        )
        deed = "started"
    lead = view.lead
    book.follow(view, always=deed == "started")
    said = await speak(service, caller, view, lead, task, kind="kt_start")
    where = f" on {' and '.join(view.machines)}" if view.machines else ""
    text = f'{view.word} "{title}" {deed} with {lead.name}{where}. '
    if installed:
        text += f"{' and '.join(installed)} was installed there for it. "
    for member in view.members:
        for one in member.times:
            text += f"{member.name} wakes {one['when']} by itself while this runs. "
    if said.held_for:
        text += f"{lead.name} {waits_for(said.held_for)} "
    text += "You are woken when it ends its turn, fails or asks something."
    return Outcome(text, did={"do": deed, "session": view.word, "title": title})


async def _move(
    service: Any,
    reach: Reach,
    caller: Caller,
    views: Sequence[SessionView],
    name: str,
    machine: str,
    args: dict[str, Any],
) -> None:
    """Bring a session to ``machine`` first, if it is not there."""
    view = meant(views, name)
    path = Path(view.path) if view and view.path else await saved_file(reach, name)
    if path is None or (caller.home and view and caller.home in view.graphs):
        return
    if named_machine(machine) == HOST_NODE and not link.reaches_others(
        as_engine(service)
    ):
        return
    folder = str(args.get("project") or "").strip()
    await move(service, reach, path, named_machine(machine), folder)


async def _is_saved_session(
    reach: Reach, views: Sequence[SessionView], name: str
) -> bool:
    if any(view.is_called(name) for view in views):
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
) -> tuple[SessionView, list[str]]:
    """The session it starts, and the packages its machine got for that."""
    wanted = Startable("worker", str(WORKER_KIND), False)
    if kind:
        wanted = await asyncio.to_thread(find_startable, kind, reach)
    project, machine, model = (
        str(args.get(key) or "").strip() for key in ("project", "machine", "model")
    )
    machine = named_machine(machine)
    folder = ""
    if project:
        live = places_elsewhere(await sessions(service))
        folder, machine = await asyncio.to_thread(
            find_folder, project, reach, machine, live
        )
    if machine not in ("", HOST_NODE):
        started = await _start_there(
            service,
            machine=machine,
            config=wanted.ref,
            is_team=wanted.is_team,
            folder=folder,
            model=model,
            title=title,
            owner=reach.owner,
            mark=mark_of(caller.kind, caller.id, call_id, name=caller.name),
            may_install=Here(service, reach).changes_host,
        )
        views = await sessions(service, only=[started["session"]], sure=True)
        return meant(views, started["session"]), started["installed"]
    begin = lifecycle.start_terrarium if wanted.is_team else lifecycle.start_creature
    session = await begin(
        service,
        config_path=wanted.ref,
        pwd=folder or reach.folder or None,
        llm=model or None,
        name=title,
        watched=False,
    )
    store = as_engine(service)._session_stores.get(session.session_id)
    if store is not None:
        await mark_started(store, caller.kind, caller.id, call_id, name=caller.name)
        await ungate(service, session.session_id)
    await record_owner(service, session, reach.owner)
    views = await sessions(service, only=[session.session_id])
    return meant(views, session.session_id), []


async def _start_there(service: Any, *, machine: str, **asked: Any) -> dict[str, Any]:
    """Start the session on another machine; what that answers."""
    engine = as_engine(service)
    if not link.reaches_others(engine):
        raise InvalidRequestError(
            f"There is no machine {machine!r}: this KT runs on this computer only"
        )
    return await link.ask(engine, "start", link.START_SECONDS, machine=machine, **asked)


__all__ = ["start"]
