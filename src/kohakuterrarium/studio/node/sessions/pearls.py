"""Change and delete pearls of the sessions of a node, whether these run or not."""

import asyncio
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.modules.output.widgets.service import WidgetMessage
from kohakuterrarium.session.pearls.written import write_out
from kohakuterrarium.session.pearls.deletion import delete_saved_pearl, deletion_made
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY, noted_file
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import once_closed
from kohakuterrarium.studio.node.sessions.deleting import files_of
from kohakuterrarium.studio.node.sessions.open_store import (
    SessionNotLiveError,
    open_store_entry,
    require_open_store,
)
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.creature.naming import graph_members, record_key
from kohakuterrarium.terrarium.creature.saved_pearls import change_saved_pearl
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@node_op("sessions.delete_pearl")
async def delete_pearl(
    service: Any, *, name: str, creature: str, pearl_id: str, version_id: str = ""
) -> dict[str, Any] | None:
    """Delete a pearl of ``creature``, by the name the session records it under.

    Returns what a copy of the session needs to do the same. When the session stops
    meanwhile it is :class:`SessionNotLiveError`, and its file may still have the pearl.
    """
    what = {"creature": creature, "pearl_id": pearl_id, "version_id": version_id}
    async with _running_store(service.engine, name) as (graph_id, store):
        return await _delete_running(service, graph_id, store, **what)


@asynccontextmanager
async def _running_store(
    engine: Any, name: str
) -> AsyncIterator[tuple[str, SessionStore]]:
    """The session ``name``; what fails because it stopped meanwhile says so."""
    graph_id, store = require_open_store(engine, name)
    try:
        yield graph_id, store
    except Exception as exc:
        if open_store_entry(engine, graph_id) is None:
            raise SessionNotLiveError(f"Session stopped: {name}") from exc
        raise


@node_op("sessions.change_pearl")
async def change_pearl(
    service: Any,
    *,
    name: str,
    creature: str,
    pearl_id: str,
    do: str,
    what: dict[str, Any],
) -> dict[str, Any]:
    """Change a pearl of ``creature``, by the name the session records it under.

    ``do`` is ``save``, ``restore``, ``state`` or ``message``; the last two are for a
    page and answer with a ``status``, the others with the pearls. When the session stops
    meanwhile it is :class:`SessionNotLiveError`.
    """
    async with _running_store(service.engine, name) as (graph_id, store):
        running = _member(service.engine, graph_id, creature)
        if running is None:
            args = store, creature, pearl_id, do, what
            return await store.run(change_saved_pearl, *args)
        match do:
            case "save":
                return await service.save_pearl(
                    running.creature_id, pearl_id=pearl_id, **what
                )
            case "restore":
                return await service.restore_pearl(
                    running.creature_id, pearl_id=pearl_id, **what
                )
            case "state":
                widgets = running.agent.output_router.widgets
                status = widgets.submit_state(pearl_id, what["state"])
                if status == "accepted":
                    await asyncio.wait([widgets.sending_state])
                    await store.run(write_out, store)
                return {"status": status}
            case "message":
                widgets = running.agent.output_router.widgets
                message = WidgetMessage(widget_id=pearl_id, **what)
                return {"status": widgets.submit_message(message)}
            case _:
                raise InvalidRequestError(f"Unknown change of a pearl: {do}")


@node_op("sessions.change_saved_pearl")
async def change_pearl_in_file(
    service: Any,
    *,
    session_ids: Sequence[str],
    creature: str,
    pearl_id: str,
    do: str,
    what: dict[str, Any],
) -> dict[str, Any] | None:
    """:func:`change_pearl` of a session that this node keeps and that does not run.

    None when it has no file of it. A copy of it elsewhere hears of the change.
    """
    engine = service.engine
    asked = {"creature": creature, "pearl_id": pearl_id, "do": do, "what": what}
    for session_id in session_ids:
        if open_store_entry(engine, session_id) is not None:
            with suppress(SessionNotLiveError):
                return await change_pearl(service, name=session_id, **asked)
    files = await asyncio.to_thread(files_of, engine, session_ids)
    for session_id in session_ids:
        if (ended := engine._ended_session(session_id)) in files:
            files = {ended: session_id}
            break
    if not files:
        return None
    path, session_id = next(iter(files.items()))
    found = await once_closed(_change_file, path, creature, pearl_id, do, what)
    engine._send_added(session_id, path)
    return found


def _change_file(path: Path, *asked: Any) -> dict[str, Any]:
    store = SessionStore(path, writer_lock=True)
    try:
        return change_saved_pearl(store, *asked)
    finally:
        store.close(update_status=False)


def _member(engine: Any, graph_id: str, creature: str) -> Any:
    """The running creature that the session records as ``creature``, if there is one."""
    members = graph_members(engine, graph_id)
    return next((one for one in members if record_key(one) == creature), None)


async def _delete_running(
    service: Any,
    graph_id: str,
    store: SessionStore,
    creature: str,
    pearl_id: str,
    version_id: str,
) -> dict[str, Any] | None:
    running = _member(service.engine, graph_id, creature)
    if running is not None:
        what = {"pearl_id": pearl_id, "version_id": version_id}
        await service.delete_pearl(running.creature_id, **what)
    else:
        await store.run(delete_saved_pearl, store, creature, pearl_id, version_id)
    return await store.run(deletion_made, store, creature, version_id)


@node_op("sessions.delete_pearl_copies")
async def delete_pearl_copies(
    service: Any,
    *,
    session_ids: Sequence[str],
    creature: str,
    pearl_id: str,
    version_id: str,
) -> dict[str, Any]:
    """Delete a pearl from every copy this node has of a session.

    Those are its files, the session that runs, and those that a merge or a split
    made of it. Returns how many ``copies`` there are and whether one ``had_it``.
    """
    engine = service.engine
    what = {"creature": creature, "pearl_id": pearl_id, "version_id": version_id}
    left = await asyncio.to_thread(files_of, engine, session_ids)
    for session_id in session_ids:
        if (store := engine._session_stores.get(session_id)) is not None:
            left[Path(store.path)] = session_id
    done: set[Path] = set()
    had_it = False
    while left:
        path, session_id = left.popitem()
        if path.resolve() in done or not path.exists():
            continue
        done.add(path.resolve())
        try:
            await _delete_in_copy(service, session_id, path, what)
            had_it = True
        except NotFoundError:
            pass
        left |= await asyncio.to_thread(_successors, path)
    return {"copies": len(done), "had_it": had_it}


async def _delete_in_copy(
    service: Any, session_id: str, path: Path, what: dict[str, str]
) -> None:
    """Delete a pearl from the session that runs from ``path``, else from the file."""
    engine = service.engine
    if running := _running(engine, path):
        try:
            await delete_pearl(service, name=running, **what)
            return
        except SessionNotLiveError:
            logger.info("Session stopped while its pearl was deleted", session=running)
    await once_closed(_delete_in_file, path, **what)
    engine._send_added(session_id, path)


def _running(engine: Any, path: Path) -> str:
    """The session that runs from the file at ``path``, if one does."""
    wanted = path.resolve()
    stores = list(engine._session_stores.items())
    return next((one for one, s in stores if Path(s.path).resolve() == wanted), "")


def _delete_in_file(path: Path, creature: str, pearl_id: str, version_id: str) -> None:
    store = SessionStore(path, writer_lock=True)
    try:
        delete_saved_pearl(store, creature, pearl_id, version_id)
    finally:
        store.close(update_status=False)


def _successors(path: Path) -> dict[Path, str]:
    """The files of the sessions that went on with the one at ``path``."""
    marker = read_session_meta(path, keys=(SUCCESSOR_KEY,)).get(SUCCESSOR_KEY) or {}
    found = [
        noted_file(target["path"], path.parent)
        for target in marker.get("targets") or ()
    ]
    return {one: normalize_session_stem(one) for one in found}


__all__ = [
    "change_pearl",
    "change_pearl_in_file",
    "delete_pearl",
    "delete_pearl_copies",
]
