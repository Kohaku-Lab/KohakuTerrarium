"""Give the controller's copies the sub-agent runs they were made without."""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.laboratory.protocols import LabNode
from kohakuterrarium.machines.answers._worker_channels import files_with
from kohakuterrarium.session.resume.staged import STAGING_FOLDER
from kohakuterrarium.session.run_sync.send import RunTee
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import finish_owned
from kohakuterrarium.session.sync.ask import mirror_ends
from kohakuterrarium.session.sync.wire import NAMESPACE
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


async def fill_runs(
    node: LabNode,
    folder: Path,
    done: Path,
    until_deleted: Callable[[str, Awaitable[bool]], Awaitable[bool]],
) -> None:
    """Send the runs of the sessions in ``folder`` whose numbers the copies lack.

    ``done`` is written afterwards, and nothing is read once it exists. A controller
    that takes no runs is asked again at the next start. ``until_deleted`` awaits what
    is sent of a session, and answers False when the session is deleted meanwhile.
    """
    if await asyncio.to_thread(done.exists):
        return
    places = (folder, config_dir() / STAGING_FOLDER)
    found = await asyncio.to_thread(files_with, "subagents", places)
    every = True
    for session_id, paths in found.items():
        newest = await asyncio.to_thread(sorted, paths, key=_written, reverse=True)
        for path in newest:
            if await mirror_ends(node, session_id) is None:
                break
            runs = RunTee(
                session_id, reader_of(path), node, NAMESPACE, "_host", only_new=True
            )
            try:
                every &= await until_deleted(session_id, runs.finish())
            finally:
                runs.stop()
            if runs.refused:
                return
    if every:
        await asyncio.to_thread(done.touch)


def _written(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


async def send_left_runs(
    node: LabNode, part_id: str, session_id: str, path: Path
) -> bool:
    """Send the runs that ``path`` has of a session another machine has now.

    Returns whether the controller has all it wants of them.
    """
    runs = RunTee(part_id, reader_of(path), node, NAMESPACE, "_host", of=session_id)
    try:
        return await runs.finish() or runs.unwanted
    finally:
        runs.stop()


def reader_of(path: Path) -> Callable[[Callable[[SessionStore], Any]], Any]:
    """What calls a function with the session at ``path``, open for that call only."""

    def read(from_store: Callable[[SessionStore], Any]) -> Any:
        store = SessionStore.open_readonly(path)
        try:
            return from_store(store)
        finally:
            store.close(update_status=False)

    async def off_loop(from_store: Callable[[SessionStore], Any]) -> Any:
        return await finish_owned(asyncio.to_thread(read, from_store))

    return off_loop


__all__ = ["fill_runs", "send_left_runs"]
