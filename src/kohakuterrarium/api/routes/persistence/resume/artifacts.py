"""Take the pictures and other artifacts of a saved session along to another machine."""

import asyncio
import shutil
from collections.abc import Awaitable, Callable
from functools import partial
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import uuid4

from fastapi import HTTPException

from kohakuterrarium.api.work_folders import WorkFolders
from kohakuterrarium.errors import KTError
from kohakuterrarium.laboratory.file_transfer import (
    FileTransferSourceError,
    stream_write_path,
)
from kohakuterrarium.llm.media.reference import (
    artifact_reference,
    file_reference_path,
    session_media_path,
    written_path,
)
from kohakuterrarium.session.artifact_sync.names import INCOMING_FOLDER, folder_files
from kohakuterrarium.session.resume.images import history_image_urls
from kohakuterrarium.session.store.records.artifacts import (
    artifact_target,
    artifacts_folder,
    carried_name,
    was_deleted,
)
from kohakuterrarium.studio.attach.workspace.machine import NodeFiles, pace_from
from kohakuterrarium.studio.attach.workspace.source import FileSource, file_in_parts
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.multi_node.service import HOST_NODE
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Larger files follow once the session runs; the model never waits for one.
_LARGE_BYTES = 8 * 1024 * 1024
_FILES_AT_ONCE = 4

_following: set[asyncio.Task] = set()


def _followed(task: asyncio.Task) -> None:
    _following.discard(task)
    if not task.cancelled() and (exc := task.exception()) is not None:
        logger.warning("large artifacts did not follow", error=str(exc))


async def send_artifacts(
    host: Any, node: str, session_rel: str, path: Path
) -> Callable[[], None]:
    """Put the artifacts of the session at ``path`` beside its copy on ``node``.

    ``session_rel`` is where that copy is in the node's config folder. The answer
    starts sending the large files.
    """
    folder = artifacts_folder(path)
    files = await asyncio.to_thread(folder_files, folder, None)
    into = PurePosixPath(session_rel).parent / folder.name
    turns = asyncio.Semaphore(_FILES_AT_ONCE)

    async def send(name: str) -> None:
        source = folder / name
        try:
            async with turns:
                await stream_write_path(
                    host,
                    node,
                    "config://",
                    str(into / name),
                    source,
                    modified=source.stat().st_mtime_ns,
                )
        except (FileNotFoundError, FileTransferSourceError, RuntimeError) as exc:
            logger.warning(
                "artifact does not follow its session",
                artifact=name,
                node=node,
                error=str(exc),
            )

    small = [name for name, found in files.items() if found.size <= _LARGE_BYTES]
    sending = [asyncio.create_task(send(name)) for name in small]
    try:
        await asyncio.gather(*sending)
    finally:
        for one in sending:
            one.cancel()

    async def send_large() -> None:
        for name in files.keys() - small:
            await send(name)

    def start() -> None:
        if len(files) > len(small):
            task = asyncio.create_task(send_large())
            _following.add(task)
            task.add_done_callback(_followed)

    return start


def bringing_pictures(
    service: Any, mirror: Any, work: WorkFolders, path: Path, target: str
) -> Callable[[], Awaitable[None]]:
    """What copies pictures the history names, and the session does not hold, into it.

    They are read where the session runs at this call, or ran last, as far as the
    caller may read there. One that cannot be had stays missing.
    """
    source = mirror.owner_of(normalize_session_stem(path)) if mirror else ""
    source = "" if source == HOST_NODE else source
    return partial(_bring_all, service, work, path, source, target)


async def _bring_all(
    service: Any, work: WorkFolders, path: Path, source: str, target: str
) -> None:
    if not source and target == HOST_NODE:
        return
    try:
        urls = await asyncio.to_thread(history_image_urls, path)
    except Exception as exc:
        # The machine that opens the session tells what is wrong with it.
        logger.warning("pictures of the history not looked up", error=str(exc))
        return
    for url in urls:
        try:
            await _bring(service, work, path, url, source, target)
        except (KTError, HTTPException, OSError, ValueError, KeyError) as exc:
            logger.info("picture stays behind", url=url, error=str(exc))


async def _bring(
    service: Any, work: WorkFolders, path: Path, url: str, source: str, target: str
) -> None:
    own = artifacts_folder(path)
    if (file := file_reference_path(url)) is not None:
        into = own / carried_name(written_path(url))
        if source == target or into.exists():
            return
        if not source:
            await asyncio.to_thread(work.paths.check, str(file), "read")
            await asyncio.to_thread(_copy, file, into)
            return
        files = NodeFiles(service, source, private_closed=not work.paths.everything)
        await _save(await files.open(written_path(url)), into)
        return
    if (reference := artifact_reference(url)) is None:
        return
    into = artifact_target(own, reference[1])
    if into.exists() or was_deleted(own, reference[1]):
        return
    here = await asyncio.to_thread(_find, url, path)
    if here is not None:
        await asyncio.to_thread(_copy, here, into)
    elif source:
        args = {"session_id": normalize_session_stem(path), "name": reference[1]}
        await _save(
            await file_in_parts(
                lambda offset, size: service.node_call(
                    "files.session_part",
                    {**args, "offset": offset, "size": size},
                    node=source,
                ),
                pace_from(service, source),
            ),
            into,
        )


def _find(url: str, path: Path) -> Path | None:
    try:
        return session_media_path(url, session_path=path)
    except KTError:
        return None


def _incoming(into: Path) -> Path:
    """Where a file is written before it gets its name."""
    into.parent.mkdir(parents=True, exist_ok=True)
    return into.with_name(f"{INCOMING_FOLDER}-{uuid4().hex}")


def _copy(source: Path, into: Path) -> None:
    partial = _incoming(into)
    try:
        shutil.copy2(source, partial)
        partial.replace(into)
    finally:
        partial.unlink(missing_ok=True)


async def _save(source: FileSource, into: Path) -> None:
    partial = await asyncio.to_thread(_incoming, into)
    try:
        with await asyncio.to_thread(partial.open, "wb") as handle:
            async for data in source.read(0, source.size):
                await asyncio.to_thread(handle.write, data)
        await asyncio.to_thread(partial.replace, into)
    finally:
        await asyncio.to_thread(partial.unlink, missing_ok=True)


__all__ = ["bringing_pictures", "send_artifacts"]
