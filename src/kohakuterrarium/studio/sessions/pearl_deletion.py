"""Delete one pearl of any session, whether the session runs or not."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ConflictError, InvalidRequestError
from kohakuterrarium.session.pearls.deletion import delete_saved_pearl
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.run_state import (
    LIFECYCLE_KEY,
    STOP_AWAY,
    saved_stop_reason,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.sessions.open_store import SessionNotLiveError
from kohakuterrarium.studio.persistence.deletion import worker_copies
from kohakuterrarium.studio.persistence.running import where_running
from kohakuterrarium.studio.sessions.deleting import is_connected, mirror_of
from kohakuterrarium.studio.sessions.summary.edit import reindex
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError


async def delete_pearl_of(
    service: Any, path: Path, session_dir: Path, creature: str, pearl_id: str
) -> None:
    """Delete ``creature``'s pearl of the session at ``path`` below ``session_dir``.

    A running session deletes it itself. Raises :class:`ConflictError` for one that
    may still run on a machine that is away.
    """
    running = await where_running(service, path)
    if running is not None:
        name, node = running
        asked = {"name": name, "creature": creature, "pearl_id": pearl_id}
        try:
            await service.node_call("sessions.delete_pearl", asked, node=node)
            return
        except NodeOperationError as exc:
            raise InvalidRequestError(
                f"{node} runs an older KohakuTerrarium that deletes no pearls."
            ) from exc
        except SessionNotLiveError:
            # It stopped meanwhile.
            pass
    copies = await asyncio.to_thread(worker_copies, [path], session_dir)
    ids = copies[0].session_ids if copies else ()
    holders = [record_of(service).holder(one) for one in ids]
    away = next(filter(None, holders), "") or await asyncio.to_thread(
        _node_that_may_run_it, path
    )
    if away and not is_connected(service, away):
        raise ConflictError(f"{away} is away and may still run this session.")
    async with _writer_of(path, mirror_of(service, session_dir), ids) as store:
        await store.run(delete_saved_pearl, store, creature, pearl_id)
        await reindex(store)


@asynccontextmanager
async def _writer_of(
    path: Path, mirror: Any, ids: tuple[str, ...]
) -> AsyncIterator[SessionStore]:
    """The one store that writes ``path``.

    That is the mirror's for the copy of another machine, whose last words may
    still arrive.
    """
    file = path.resolve()
    mirrored = [one for one in ids if mirror and mirror.path_of(one).resolve() == file]
    for session_id in mirrored:
        mirror.release(session_id)
    if mirrored:
        try:
            yield mirror.store_for(mirrored[0])
        finally:
            mirror.release(mirrored[0])
        return
    store = await asyncio.to_thread(SessionStore, path)
    try:
        yield store
    finally:
        await asyncio.to_thread(store.close, update_status=False)


def _node_that_may_run_it(path: Path) -> str:
    """The machine a saved session was last known to run on, if it did not end."""
    meta = read_session_meta(path, keys=(LIFECYCLE_KEY, "status", "on_node"))
    node = str(meta.get("on_node") or "")
    row = {
        "lifecycle": meta.get(LIFECYCLE_KEY),
        "status": meta.get("status"),
        "node_id": node,
    }
    return node if saved_stop_reason(row) == STOP_AWAY else ""


__all__ = ["delete_pearl_of"]
