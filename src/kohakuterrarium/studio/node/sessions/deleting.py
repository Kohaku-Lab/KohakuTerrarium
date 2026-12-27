"""Delete the files that a node has of saved sessions."""

import asyncio
import shutil
from collections.abc import Sequence
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any

from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.resume.staged import STAGING_FOLDER, without_file
from kohakuterrarium.studio.node.sessions.handles import has_session
from kohakuterrarium.studio.node.sessions.stopping import stop_session
from kohakuterrarium.studio.persistence.artifacts.use import count_files
from kohakuterrarium.studio.persistence.deleted import note_deleted
from kohakuterrarium.studio.persistence.store import delete_session_files
from kohakuterrarium.studio.persistence.viewer.paths import (
    all_session_files,
    normalize_session_stem,
)
from kohakuterrarium.terrarium.budding.copies import births_in, tidy_left
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.config_dir import config_dir, saved_sessions_dir
from kohakuterrarium.utils.deferred import deferred

delete_desks_of = deferred("kohakuterrarium.computer.desks:delete_desks_of")
desks_of = deferred("kohakuterrarium.computer.desks:desks_of")


@node_op("sessions.delete_saved")
async def delete_saved(
    service: Any, *, session_ids: Sequence[str], artifacts: bool = False
) -> dict[str, Any]:
    """Delete the files of sessions, a running one after it was stopped.

    ``artifacts`` includes their pictures, videos, other files and desktops.
    """
    engine = service.engine
    files: set[Path] = set()
    for session_id in session_ids:
        if (store := engine._session_stores.get(session_id)) is not None:
            files.add(Path(store.path))
        await engine.arrivals.end_in(session_id, "deleted")
        if has_session(engine, session_id):
            await stop_session(service, session_id=session_id, end_conversation=True)
    async with AsyncExitStack() as unread:
        for session_id in session_ids:
            await unread.enter_async_context(engine._deleting_ended(session_id))
        files |= {*await asyncio.to_thread(files_of, engine, session_ids)}
        # For creatures that run here without the host.
        await asyncio.to_thread(note_deleted, saved_sessions_dir(), session_ids)
        if artifacts:
            await delete_desks_of(session_ids)
            for folder in await asyncio.to_thread(without_file, session_ids):
                await asyncio.to_thread(shutil.rmtree, folder, ignore_errors=True)
        return {"files": await asyncio.to_thread(_delete, files, artifacts)}


@node_op("sessions.saved_files")
async def saved_files(service: Any, *, session_ids: Sequence[str]) -> dict[str, int]:
    """How many pictures, videos and other files sessions have here, their size, and
    how many desktops."""

    def count() -> dict[str, int]:
        files, size = count_files(files_of(service.engine, session_ids))
        return {"files": files, "bytes": size}

    counts, desks = await asyncio.gather(
        asyncio.to_thread(count), desks_of(session_ids)
    )
    return counts | {"desks": len(desks)}


def files_of(engine: Any, session_ids: Sequence[str]) -> dict[Path, str]:
    """The files of sessions made here, and the copies sent here to be resumed.

    Each comes with its session id.
    """
    wanted = set(session_ids)
    found = {path: one for one in wanted if (path := engine._ended_session(one))}
    if (folder := engine._session_dir or engine._split_dir) is not None:
        named = {p: normalize_session_stem(p) for p in all_session_files(Path(folder))}
        found |= {path: name for path, name in named.items() if name in wanted}
    for path in (config_dir() / STAGING_FOLDER).glob("*/*.kohakutr"):
        if (session_id := _session_id(path)) in wanted:
            found[path] = session_id
    return {path: one for path, one in found.items() if path.exists()}


def _session_id(path: Path) -> str:
    try:
        meta = read_session_meta(path, keys=("session_id",))
    except Exception:  # noqa: BLE001 - not a session that can be told apart
        return ""
    return str(meta.get("session_id") or path.stem)


def _delete(files: set[Path], artifacts: bool) -> int:
    deleted = 0
    births = [own for path in files for own in births_in(path)]
    staging = (config_dir() / STAGING_FOLDER).resolve()
    for path in sorted(files):
        if path.exists():
            stem = normalize_session_stem(path)
            gone = delete_session_files(stem, path.parent, artifacts=artifacts)
            deleted += len(gone)
        folder = path.parent
        if folder.parent.resolve() == staging and not any(folder.glob("*.artifacts")):
            # The folder was made for this copy.
            shutil.rmtree(folder, ignore_errors=True)
    tidy_left(births, {path.parent for path in files})
    return deleted


__all__ = ["delete_saved", "files_of", "saved_files"]
