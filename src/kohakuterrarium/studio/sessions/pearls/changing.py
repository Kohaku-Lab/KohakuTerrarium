"""Change one pearl of any session, where that runs or else in its file."""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError, WorkspaceFileError
from kohakuterrarium.studio.node.sessions.open_store import SessionNotLiveError
from kohakuterrarium.studio.persistence.deletion import worker_copies
from kohakuterrarium.studio.persistence.one_resume import one_resume
from kohakuterrarium.studio.persistence.running import where_running
from kohakuterrarium.studio.sessions.deleting import is_connected, mirror_of
from kohakuterrarium.studio.sessions.pearls.copies import owner_of, writer_of
from kohakuterrarium.studio.sessions.summary.edit import reindex
from kohakuterrarium.terrarium.creature.saved_pearls import change_saved_pearl
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError


async def change_pearl_of(
    service: Any,
    path: Path,
    session_dir: Path,
    creature: str,
    pearl_id: str,
    do: str,
    **what: Any,
) -> dict[str, Any]:
    """``save``, ``restore``, set the ``state`` of a pearl or send its ``message``.

    ``path`` is the session below ``session_dir``. No resume of it runs meanwhile. One
    that another machine goes on with is changed there; while that is away it is a
    :class:`WorkspaceFileError`. A message needs the running session.
    """
    asked = {"creature": creature, "pearl_id": pearl_id, "do": do, "what": what}
    async with one_resume(path):
        if running := await where_running(service, path):
            name, node = running
            try:
                return await _ask(
                    service, node, "sessions.change_pearl", name=name, **asked
                )
            except SessionNotLiveError:
                pass  # It stopped meanwhile.
        copies = await asyncio.to_thread(worker_copies, [path], session_dir)
        ids = copies[0].session_ids if copies else ()
        if copies and (owner := await asyncio.to_thread(owner_of, path)):
            if not is_connected(service, owner):
                raise WorkspaceFileError(
                    "away", f"This session is on {owner}, which is not connected"
                )
            operation = "sessions.change_saved_pearl"
            done = await _ask(service, owner, operation, session_ids=ids, **asked)
            if done is not None:
                return done
        async with writer_of(path, mirror_of(service, session_dir), ids) as store:
            args = store, creature, pearl_id, do, what
            done = await store.run(change_saved_pearl, *args)
            await reindex(store)
            return done


async def _ask(service: Any, node: str, operation: str, **asked: Any) -> Any:
    try:
        return await service.node_call(operation, asked, node=node)
    except NodeOperationError as exc:
        raise InvalidRequestError(
            f"{node} runs an older KohakuTerrarium that cannot do this."
        ) from exc


__all__ = ["change_pearl_of"]
