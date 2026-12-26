"""Bring the mirror of a session that no longer runs up to date from its file."""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.output.text_buffer import (
    cut_off_texts,
    record_cut_off_texts,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import finish_owned, open_owned_store
from kohakuterrarium.session.sync.ask import mirror_ends
from kohakuterrarium.session.sync.send import SessionAt, SessionEventTee
from kohakuterrarium.session.sync.wire import continues
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


async def complete_mirror(
    node: Any,
    session_id: str,
    path: str | Path,
    *,
    session_at: SessionAt | None = None,
    records_sent: asyncio.Event | None = None,
) -> bool:
    """Bring the mirror of a session that no longer runs up to date from its file.

    A mirror that another machine continues is left alone. One that holds events the
    file does not, because this machine died before it wrote them, keeps its events
    and is told why the session ended. Text begun when the program ended becomes an
    event first. ``records_sent`` is set when only artifacts and
    sub-agent runs are still to come. False when some of those were not taken. Raises
    when the controller does not answer.
    """
    ends = await mirror_ends(node, session_id)
    if ends is None:
        return True
    store = await open_owned_store(SessionStore.open_readonly, path)
    try:
        whole = await store.run(continues, store, ends)
        if whole and await store.run(cut_off_texts, store):
            await asyncio.to_thread(store.close, update_status=False)
            await finish_owned(asyncio.to_thread(_record_cut_off, path))
            store = await open_owned_store(SessionStore.open_readonly, path)
        if not whole:
            logger.warning(
                "session-sync: the file of %r lacks events its mirror has", session_id
            )
        held = {name: count for name, (count, *_last) in ends.items()}
        tee = SessionEventTee(session_id, store, node, held=held, session_at=session_at)
        if records_sent is not None:
            tee.records_sent = records_sent
        await tee.send_rest(events=whole)
        await mirror_ends(node, session_id)
        return tee.rest_sent
    finally:
        await asyncio.to_thread(store.close, update_status=False)


def _record_cut_off(path: str | Path) -> None:
    """Record in the file the text its program had begun; a failure loses only that.

    When the session runs again, its new program has done so.
    """
    try:
        store = SessionStore(path, writer_lock=True)
        try:
            record_cut_off_texts(store)
        finally:
            store.close(update_status=False)
    except SessionLockedError:
        return
    except Exception:
        logger.warning("session-sync: begun text not kept", exc_info=True)


__all__ = ["complete_mirror"]
