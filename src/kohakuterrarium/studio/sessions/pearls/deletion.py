"""Delete one pearl of any session, on every machine that has a copy of the session."""

import asyncio
from pathlib import Path
from typing import Any, NamedTuple

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.laboratory._internal.client import RequestTimeoutError
from kohakuterrarium.session.machines import HOST_NODE
from kohakuterrarium.session.pearls.deletion import delete_saved_pearl, hide_pearl
from kohakuterrarium.session.pearls.record import new_version_id
from kohakuterrarium.studio.node.sessions.open_store import SessionNotLiveError
from kohakuterrarium.studio.persistence.deletion import worker_copies
from kohakuterrarium.studio.persistence.kept_copy import KeptCopy, copy_from
from kohakuterrarium.studio.persistence.one_resume import one_resume
from kohakuterrarium.studio.persistence.running import where_running
from kohakuterrarium.studio.sessions.deleting import mirror_of
from kohakuterrarium.studio.sessions.pearls.copies import (
    PearlCopy,
    delete_in_mirror,
    delete_there,
    note_copy,
    owner_of,
    writer_of,
)
from kohakuterrarium.studio.sessions.summary.edit import reindex
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.service.node.unanswered import kind_of


async def delete_pearl_there(
    service: Any, node: str, graph_id: str, creature_id: str, pearl_id: str
) -> tuple[list[str], KeptCopy] | None:
    """Delete a pearl of a creature that runs on the machine ``node``.

    Returns the machines that still have to delete it, and the copy here; None when
    there is no copy, and nothing was done.
    """
    copy = await copy_from(service, node, graph_id, creature_id)
    if copy is None:
        return None
    folder = service.mirror.folder.parent
    waiting = await delete_pearl_of(
        service,
        copy.path,
        folder,
        copy.record_key,
        pearl_id,
        running=(graph_id, node),
    )
    return waiting, copy


async def delete_pearl_of(
    service: Any,
    path: Path,
    session_dir: Path,
    creature: str,
    pearl_id: str,
    *,
    running: tuple[str, str] | None = None,
) -> list[str]:
    """Delete ``creature``'s pearl of the session at ``path`` below ``session_dir``.

    It is gone here at once. Returns the machines that still have to delete it.
    ``running`` is the session id and the machine when it is known to run.
    """
    async with one_resume(path):
        return await _delete(service, path, session_dir, creature, pearl_id, running)


async def _delete(
    service: Any,
    path: Path,
    session_dir: Path,
    creature: str,
    pearl_id: str,
    running: tuple[str, str] | None,
) -> list[str]:
    version_id = new_version_id()
    what = {"creature": creature, "pearl_id": pearl_id, "version_id": version_id}
    running = running or await where_running(service, path)
    ran = await _delete_running(service, running, what) if running else None
    copies = await asyncio.to_thread(worker_copies, [path], session_dir)
    ids = copies[0].session_ids if copies else ()
    mirror = mirror_of(service, session_dir)
    if ran is not None:
        if ran.node != HOST_NODE:
            known = (running[0], *ids)
            await delete_in_mirror(mirror, path, known, what, ran.made)
    else:
        owned = bool(copies and await asyncio.to_thread(owner_of, path))
        async with writer_of(path, mirror, ids) as store:
            # What another machine records may still arrive: it stays the one writer.
            delete = hide_pearl if owned else delete_saved_pearl
            await store.run(delete, store, creature, pearl_id, version_id)
            await reindex(store)
    waiting = []
    for copy in copies:
        if ran is not None and ran.answered and copy.node == ran.node:
            continue
        there = PearlCopy(copy.node, copy.session_ids, **what)
        number = await asyncio.to_thread(note_copy, session_dir, there)
        if not await delete_there(service, session_dir, there, number):
            waiting.append(copy.node)
    return waiting


class _Ran(NamedTuple):
    """The machine that was told to delete it from its running session.

    ``made`` is what it recorded. Whether it did is not known when it has not answered.
    """

    node: str
    made: dict[str, Any] | None
    answered: bool


async def _delete_running(
    service: Any, running: tuple[str, str], what: dict[str, str]
) -> _Ran | None:
    """Have a running session delete it; None when it does not run any more."""
    name, node = running
    try:
        made = await service.node_call(
            "sessions.delete_pearl", {"name": name, **what}, node=node
        )
    except (NodeLostError, RequestTimeoutError) as exc:
        if node == HOST_NODE or not kind_of(exc):
            raise
        return _Ran(node, None, False)
    except NodeOperationError as exc:
        raise InvalidRequestError(
            f"{node} runs an older KohakuTerrarium that deletes no pearls."
        ) from exc
    except SessionNotLiveError:
        # It stopped meanwhile.
        return None
    return _Ran(node, made, True)


__all__ = ["delete_pearl_of", "delete_pearl_there"]
