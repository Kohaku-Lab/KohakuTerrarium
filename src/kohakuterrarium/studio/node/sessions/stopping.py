"""Stop sessions of a node and mark their files as paused or ended."""

import asyncio
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.session.store.lifecycle.open import close_owned, finish_owned
from kohakuterrarium.studio.node.sessions.handles import has_session
from kohakuterrarium.studio.persistence.resume.one_at_a_time import one_end
from kohakuterrarium.studio.sessions import index_hooks
from kohakuterrarium.studio.sessions import live as _live
from kohakuterrarium.studio.sessions.registry import meta_for, stores_for
from kohakuterrarium.studio.sessions.stop import marks
from kohakuterrarium.studio.sessions.store_attach import mirror_dir
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.session.unload import unload_session_graph
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@node_op("sessions.stop")
async def stop_session(
    service: Any, *, session_id: str, end_conversation: bool = False
) -> None:
    """Stop a session; its conversation stays open unless ``end_conversation``.

    One that is just starting or being resumed ends at once: of a first start nothing
    stays, and a saved session is as it was before. The files are marked before the
    runtime goes. When marking or stopping fails, the marks are put back and the
    session goes on running. A stop that has begun ends also for a caller that is
    cancelled meanwhile.
    """
    stores = service.engine._restoring_stores, service.engine._session_stores
    found = next((one[session_id] for one in stores if session_id in one), None)
    files = () if found is None else (Path(found.path),)
    how = "ended" if end_conversation else "stopped"
    async with one_end(*files, how=how):
        await finish_owned(_stop(service, session_id, files, how))


async def _stop(
    service: Any, session_id: str, files: tuple[Path, ...], how: str
) -> None:
    engine = service.engine
    metas = meta_for(engine)
    end_conversation = how == "ended"
    ended = await engine.arrivals.end_in(session_id, how)
    if not has_session(engine, session_id):
        # The graph of a session can have been merged into another.
        metas.pop(session_id, None)
        if not ended and not files:
            raise KeyError(f"session {session_id!r} not found")
        await asyncio.to_thread(leave_closed, files, ended=end_conversation)
        return
    store = engine._session_stores.get(session_id) or stores_for(engine).get(session_id)
    before = marks.read_mark(store) if store is not None else None
    mark = marks.stopped_mark(end_conversation=end_conversation)
    copies: list[tuple[Path, marks.Mark]] = []
    if store is not None:
        marks.set_mark(store, mark)
    try:
        copies = marks.mark_copies(
            marks.host_copies(
                [session_id], metas, mirror_dir(service), live_store=store
            ),
            mark,
        )
        await unload_session_graph(engine, session_id)
    except (Exception, asyncio.CancelledError):
        if store is not None:
            marks.set_mark(store, before)
        marks.restore_copies(copies)
        raise

    metas.pop(session_id, None)
    stores_for(engine).pop(session_id, None)
    engine._session_stores.pop(session_id, None)
    if store is not None:
        _live.untrack_store(store)
    await asyncio.to_thread(index_hooks.detach, session_id)
    if store is not None:
        await _close(store, session_id)
    logger.info(
        "Session ended" if end_conversation else "Session stopped",
        session_id=session_id,
    )


def leave_closed(paths: Iterable[Path], *, ended: bool) -> None:
    """Have sessions that do not run not come back by themselves (requires blocking).

    ``ended`` closes their conversations too.
    """
    for path in paths:
        _live.live_sessions().remove(path)
        if ended:
            marks.mark_copies([path], marks.stopped_mark(end_conversation=True))
        marks.note_stopped([path])


@node_op("sessions.records_sent")
async def records_sent(service: Any, *, session_id: str) -> None:
    """Return once the host has every record of a session that ended on this node."""
    if (wait := service.engine._records_sent) is not None:
        await wait(session_id)


async def _close(store: Any, session_id: str) -> None:
    try:
        await close_owned(store)
    except Exception as exc:  # noqa: BLE001 - the session itself has stopped
        logger.warning(
            "Failed to close session store on stop",
            session_id=session_id,
            error=str(exc),
            exc_info=True,
        )
