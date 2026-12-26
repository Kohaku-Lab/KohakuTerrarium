"""Running creatures take what they are from their files again."""

import asyncio
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ConflictError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.sessions.changing.reloading import reloading
from kohakuterrarium.studio.node.sessions.changing.remaking import (
    as_written,
    is_at_work,
    renew_prompts,
    write_into,
)
from kohakuterrarium.studio.node.sessions.open_store import require_open_store
from kohakuterrarium.studio.node.sessions.stopping import stop_session
from kohakuterrarium.studio.persistence.resume.one_at_a_time import one_resume
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.terrarium.graph.manifest import load_manifest
from kohakuterrarium.terrarium.recipe.again import NOTHING
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@node_op("sessions.reread")
async def reread_session(
    service: Any,
    *,
    session_id: str,
    folder: str = "",
    choices: bool = True,
    changed: Collection[str] | None = None,
    renamed: Mapping[str, str] = NOTHING,
) -> dict[str, Any]:
    """Load the session again with what the files of its creatures say now.

    The conversations and the ids stay. ``folder`` as in :func:`as_written`, with
    ``changed`` and ``renamed``. Without ``choices`` what was picked in the session
    (model, tools, plugins) goes for each creature whose config is read anew, so that
    the files alone decide.
    Raises :class:`ConflictError` while a creature works, and what is wrong with the
    files before anything is stopped.
    """
    engine = service.engine
    session_id, store = require_open_store(engine, session_id)
    members = [
        engine.get_creature(cid) for cid in engine.get_graph(session_id).creature_ids
    ]
    if any(is_at_work(creature) for creature in members):
        raise ConflictError("A creature of the session is still at work")
    # From here on an input waits, so none is lost with the session that ends.
    with reloading(engine, session_id):
        # Who stops or deletes it meanwhile finds nothing that comes back.
        async with one_resume(store.path):
            about = {"changed": changed, "renamed": renamed}
            return await _load_again(
                service, session_id, store, folder, choices, **about
            )


async def _load_again(
    service: Any, session_id: str, store: Any, folder: str, choices: bool, **about: Any
) -> dict[str, Any]:
    engine, path = service.engine, Path(store.path)
    manifest = await store.run(load_manifest, store)
    meta = await store.run(store.load_meta)
    now = await asyncio.to_thread(as_written, manifest, meta, folder, **about)
    await stop_session(service, session_id=session_id)
    before = await asyncio.to_thread(
        write_into, path, now, choices=choices, from_files=True
    )
    try:
        session = await resume_session(service, path)
    except BaseException:
        logger.exception("Session not loaded with its new files", path=str(path))
        await asyncio.to_thread(write_into, path, before)
        await resume_session(service, path)
        raise
    renew_prompts(engine, session.session_id, now.reread)
    return session.to_dict()


async def reread_saved(
    path: Path,
    folder: str,
    changed: Collection[str] | None = None,
    renamed: Mapping[str, str] = NOTHING,
) -> frozenset[str]:
    """Like :func:`reread_session` without choices, for the file of a session that is
    not loaded; the records of those whose prompt is to be renewed."""

    def rewrite() -> frozenset[str]:
        store = SessionStore(path, writer_lock=True)
        try:
            saved, meta = load_manifest(store), store.load_meta()
        finally:
            store.close(update_status=False)
        now = as_written(saved, meta, folder, changed=changed, renamed=renamed)
        write_into(path, now, choices=False, from_files=True)
        return now.reread

    return await asyncio.to_thread(rewrite)


__all__ = ["reread_saved", "reread_session"]
