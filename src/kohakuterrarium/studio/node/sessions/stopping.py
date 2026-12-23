"""Stop sessions of a node and mark their files as paused or ended."""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.session import run_state
from kohakuterrarium.studio.node.sessions.handles import has_session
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

    The files are marked before the runtime goes. When marking or stopping fails,
    the marks are put back and the session goes on running.
    """
    engine = service.engine
    metas = meta_for(engine)
    if not has_session(engine, session_id):
        # The graph of a session can have been merged into another.
        metas.pop(session_id, None)
        raise KeyError(f"session {session_id!r} not found")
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
        # Unloading stops every creature; that must not read as the user
        # stopping them.
        if store is not None:
            run_state.freeze(store)
        await unload_session_graph(engine, session_id)
    except (Exception, asyncio.CancelledError):
        if store is not None:
            run_state.thaw(store)
            marks.set_mark(store, before)
        marks.restore_copies(copies)
        raise

    metas.pop(session_id, None)
    stores_for(engine).pop(session_id, None)
    engine._session_stores.pop(session_id, None)
    if store is not None:
        _live.untrack_store(store)
    await _leave_lists(session_id)
    if store is not None:
        await _close(store, session_id)
    logger.info(
        "Session ended" if end_conversation else "Session stopped",
        session_id=session_id,
    )


@node_op("sessions.records_sent")
async def records_sent(service: Any, *, session_id: str) -> None:
    """Return once the host has every record of a session that ended on this node."""
    if (wait := service.engine._records_sent) is not None:
        await wait(session_id)


async def _leave_lists(session_id: str) -> None:
    """Write the last state of the session's row and stop following the session."""
    hook = index_hooks.registry().pop(session_id, None)
    if hook is None:
        return
    try:
        try:
            await asyncio.to_thread(hook.flush)
        finally:
            await asyncio.to_thread(hook.detach)
    except Exception as exc:  # noqa: BLE001 - the session itself has stopped
        logger.warning(
            "Failed to detach session-index hook on stop",
            session_id=session_id,
            error=str(exc),
            exc_info=True,
        )


async def _close(store: Any, session_id: str) -> None:
    try:
        await asyncio.to_thread(store.close, update_status=False)
    except Exception as exc:  # noqa: BLE001 - the session itself has stopped
        logger.warning(
            "Failed to close session store on stop",
            session_id=session_id,
            error=str(exc),
            exc_info=True,
        )
