"""Delete one pearl of any session, on every machine that has a copy of the session."""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.session.pearls.deletion import delete_saved_pearl, hide_pearl
from kohakuterrarium.session.pearls.record import new_version_id
from kohakuterrarium.studio.node.sessions.open_store import SessionNotLiveError
from kohakuterrarium.studio.persistence.deletion import worker_copies
from kohakuterrarium.studio.persistence.running import where_running
from kohakuterrarium.studio.sessions.deleting import mirror_of
from kohakuterrarium.studio.sessions.pearl_copies import (
    PearlCopy,
    delete_there,
    note_copy,
    owner_of,
    writer_of,
)
from kohakuterrarium.studio.sessions.summary.edit import reindex
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError


async def delete_pearl_of(
    service: Any, path: Path, session_dir: Path, creature: str, pearl_id: str
) -> list[str]:
    """Delete ``creature``'s pearl of the session at ``path`` below ``session_dir``.

    It is gone here at once. Returns the machines that still have to delete it.
    """
    version_id = new_version_id()
    what = {"creature": creature, "pearl_id": pearl_id, "version_id": version_id}
    ran_on = await _delete_running(service, path, what)
    copies = await asyncio.to_thread(worker_copies, [path], session_dir)
    if not ran_on:
        ids = copies[0].session_ids if copies else ()
        owned = bool(copies and await asyncio.to_thread(owner_of, path))
        async with writer_of(path, mirror_of(service, session_dir), ids) as store:
            # What another machine records may still arrive: it stays the one writer.
            delete = hide_pearl if owned else delete_saved_pearl
            await store.run(delete, store, creature, pearl_id, version_id)
            await reindex(store)
    waiting = []
    for copy in copies:
        if copy.node == ran_on:
            continue
        there = PearlCopy(copy.node, copy.session_ids, **what)
        number = await asyncio.to_thread(note_copy, session_dir, there)
        if not await delete_there(service, session_dir, there, number):
            waiting.append(copy.node)
    return waiting


async def _delete_running(service: Any, path: Path, what: dict[str, str]) -> str:
    """Have a running session delete it; the machine that did, empty without one."""
    running = await where_running(service, path)
    if running is None:
        return ""
    name, node = running
    try:
        await service.node_call(
            "sessions.delete_pearl", {"name": name, **what}, node=node
        )
    except NodeOperationError as exc:
        raise InvalidRequestError(
            f"{node} runs an older KohakuTerrarium that deletes no pearls."
        ) from exc
    except SessionNotLiveError:
        # It stopped meanwhile.
        return ""
    return node


__all__ = ["delete_pearl_of"]
