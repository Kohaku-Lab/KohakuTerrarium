"""Delete pearls of the sessions of a node, whether these run or not."""

import asyncio
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.pearls.deletion import delete_saved_pearl, deletion_made
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.resume.target import SUCCESSOR_KEY, noted_file
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.sessions.deleting import files_of
from kohakuterrarium.studio.node.sessions.open_store import (
    SessionNotLiveError,
    open_store_entry,
    require_open_store,
)
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.creature.naming import graph_members, record_key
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
    graph_id, store = require_open_store(service.engine, name)
    what = {"creature": creature, "pearl_id": pearl_id, "version_id": version_id}
    try:
        return await _delete_running(service, graph_id, store, **what)
    except Exception as exc:
        if open_store_entry(service.engine, graph_id) is None:
            raise SessionNotLiveError(f"Session stopped: {name}") from exc
        raise


async def _delete_running(
    service: Any,
    graph_id: str,
    store: SessionStore,
    creature: str,
    pearl_id: str,
    version_id: str,
) -> dict[str, Any] | None:
    members = graph_members(service.engine, graph_id)
    running = next((one for one in members if record_key(one) == creature), None)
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
    await asyncio.to_thread(_delete_in_file, path, **what)
    engine._send_added(session_id, path)


def _running(engine: Any, path: Path) -> str:
    """The session that runs from the file at ``path``, if one does."""
    wanted = path.resolve()
    stores = list(engine._session_stores.items())
    return next((one for one, s in stores if Path(s.path).resolve() == wanted), "")


def _delete_in_file(path: Path, creature: str, pearl_id: str, version_id: str) -> None:
    store = SessionStore(path)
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


__all__ = ["delete_pearl", "delete_pearl_copies"]
