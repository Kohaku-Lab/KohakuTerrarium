"""Make branches of what machines recorded of sessions that others went on with.

A part lies on this computer from the moment its machine has sent it. It is brought into
the session where that runs, or into its file; until that is possible it waits, also
over a restart.
"""

import asyncio
import shutil
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import uuid4

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.laboratory.file_transfer import stream_write_path
from kohakuterrarium.session.artifact_sync.names import folder_files
from kohakuterrarium.session.building import discard, place
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.session.machines.parts import (
    COMPLETE_KEY,
    PART_KEY,
    complete_parts,
    is_runs_part,
    kept_apart_as,
)
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.resume.staged import staged_path
from kohakuterrarium.session.resume.target import SUCCESSOR_KEY
from kohakuterrarium.session.run_state import read_lifecycle
from kohakuterrarium.session.run_sync.bring import bring_runs
from kohakuterrarium.session.run_sync.leave_out import whole_copy
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.identity import new_conversation_id
from kohakuterrarium.session.store.records.artifacts import artifacts_folder
from kohakuterrarium.session.sync import SessionMirrorWriter
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
    push_index_update,
)
from kohakuterrarium.studio.persistence.viewer.paths import listing_folder
from kohakuterrarium.terrarium.multi_node.record import is_being_resumed
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.terrarium.session.parting.bring import bring_into_file
from kohakuterrarium.terrarium.session.shown_name import name_in_meta
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# A part that has to wait is looked at after the first, then after twice as long each time.
LOOK_AGAIN_SECONDS = (2.0, 30.0)
_AFTER_FAILURE_SECONDS = 60.0


class PartKeeper:
    """Brings the parts that ``mirror`` receives into the sessions of ``service``."""

    def __init__(self, service: Any, mirror: SessionMirrorWriter) -> None:
        self._service = service
        self._mirror = mirror
        self._waiting: dict[str, float] = {}
        self._task: asyncio.Task | None = None
        mirror.on_part = self.take

    async def begin(self) -> None:
        """Go on with the parts that waited when this computer stopped."""
        folder = self._mirror.parts_folder
        for part_id in await asyncio.to_thread(complete_parts, folder):
            self.take(part_id)

    def take(self, part_id: str) -> None:
        """Bring a complete part in as soon as that is possible."""
        self._waiting.setdefault(part_id, 0.0)
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._run())

    def close(self) -> None:
        """Stop; what waits is taken up by the next start."""
        self._mirror.on_part = lambda _part_id: None
        if self._task is not None:
            self._task.cancel()

    async def _run(self) -> None:
        clock = asyncio.get_running_loop().time
        pauses: dict[str, float] = {}
        while self._waiting:
            for part_id, due in list(self._waiting.items()):
                if due > clock():
                    continue
                try:
                    done = await self._bring(part_id)
                except Exception as exc:  # noqa: BLE001 - it is tried again
                    logger.warning(
                        "what a machine recorded alone is not in its session yet",
                        part=part_id,
                        error=str(exc),
                        exc_info=True,
                    )
                    self._waiting[part_id] = clock() + _AFTER_FAILURE_SECONDS
                    continue
                if done:
                    del self._waiting[part_id]
                    pauses.pop(part_id, None)
                else:
                    pause = pauses.get(part_id, LOOK_AGAIN_SECONDS[0])
                    pauses[part_id] = min(2 * pause, LOOK_AGAIN_SECONDS[1])
                    self._waiting[part_id] = clock() + pause
            if self._waiting:
                await asyncio.sleep(LOOK_AGAIN_SECONDS[0])

    async def _bring(self, part_id: str) -> bool:
        """Bring a part in and delete its file; False when that has to wait."""
        path = self._mirror.path_of(part_id)
        if not path.exists():
            return True
        part = (await asyncio.to_thread(read_session_meta, path))[PART_KEY]
        session_id = part["session_id"]
        only_runs = is_runs_part(part_id)
        if only_runs:
            if self._mirror.path_of(part["id"]).exists():
                # Its branch comes first.
                return False
            session_id = await asyncio.to_thread(self._goes_on_as, part)
        if not self._mirror.is_deleted(session_id):
            if is_being_resumed(self._service, session_id):
                return False
            node = self._runs_on(session_id)
            if only_runs and node not in (None, HOST_NODE):
                # That machine is not sent them; a page reads them from the copy here.
                store = self._mirror.store_for(session_id)
                await store.run(bring_runs, store, path)
                # The part is deleted next, so they have to be in the file.
                await store.run(store.flush)
            elif node is not None:
                await self._bring_to(node, session_id, path)
            elif not await self._bring_into_file(session_id, part, path):
                return False
            logger.info(
                "what a machine recorded alone is in its session",
                session_id=session_id,
                machine=part["machine"],
            )
        await asyncio.to_thread(_delete, path)
        return True

    def _goes_on_as(self, part: dict) -> str:
        """The session a part belongs to, or the one that was made of the part."""
        session_id = part["session_id"]
        file = self._mirror.path_of(session_id)
        meta = read_session_meta(file) if file.exists() else {}
        if self._runs_on(session_id) or (meta and not meta.get(SUCCESSOR_KEY)):
            return session_id
        return kept_apart_as(part)

    def _runs_on(self, session_id: str) -> str | None:
        if self._service.is_here(graph_id=session_id):
            return HOST_NODE
        return graph_homes(self._service).get(session_id)

    async def _bring_to(self, node: str, session_id: str, path: Path) -> None:
        """Have the machine that runs the session add the part."""
        at, staged = str(path), False
        if node != HOST_NODE:
            at, staged = await self._send(node, path), True
        args = {"session_id": session_id, "path": at, "staged": staged}
        await self._service.node_call("sessions.bring_in", args, node=node)

    async def _send(self, node: str, path: Path) -> str:
        """Copy a part and its artifacts to ``node``; return where, below its config."""
        host = self._service._host
        rel = staged_path(uuid4().hex, path.name)
        copy = await asyncio.to_thread(whole_copy, path)
        try:
            await stream_write_path(host, node, "config://", rel, copy or path)
        finally:
            if copy is not None:
                await asyncio.to_thread(discard, copy)
        folder = artifacts_folder(path)
        into = PurePosixPath(rel).parent / folder.name
        for name in await asyncio.to_thread(folder_files, folder, None):
            await stream_write_path(
                host, node, "config://", str(into / name), folder / name
            )
        return rel

    async def _bring_into_file(self, session_id: str, part: dict, path: Path) -> bool:
        """Add the part to a session that does not run; False when another has it."""
        file = self._mirror.path_of(session_id)
        meta = await asyncio.to_thread(read_session_meta, file) if file.exists() else {}
        owner = meta.get("on_node") or HOST_NODE
        if owner != HOST_NODE and owner not in self._service.connected_nodes():
            if read_lifecycle(meta).get("live"):
                return False
        self._mirror.release(session_id)
        try:
            if meta and not meta.get(SUCCESSOR_KEY):
                await asyncio.to_thread(_add_to, file, path)
            elif not is_runs_part(path.stem):
                # A session that was joined or divided has no log of its own to go on.
                folder = self._mirror.folder
                await asyncio.to_thread(_keep_apart, path, folder, part, meta)
        except SessionLockedError:
            return False
        return True


def _add_to(file: Path, path: Path) -> None:
    store = SessionStore(file, writer_lock=True)
    try:
        bring_into_file(store, path)
        # The part is deleted next, so it has to be in the file.
        store.flush()
        store.checkpoint()
        push_index_update(store, get_session_index_default(listing_folder(file)))
    finally:
        store.close(update_status=False)


def _keep_apart(path: Path, folder: Path, part: dict, meta: dict) -> None:
    """Make a saved session of a part whose session is no more, unless there is one."""
    session_id = part["session_id"]
    copy_id = kept_apart_as(part)
    target = folder / f"{copy_id}.kohakutr"
    if target.exists():
        return
    store = SessionStore(path, writer_lock=True)
    try:
        own = store.load_meta()
        name = meta.get("name") or name_in_meta(own, session_id)
        store.meta.update(
            {
                "session_id": copy_id,
                "conversation_id": new_conversation_id(),
                "name": f"{name} ({part['machine']})",
                "status": "paused",
                "conversation_open": False,
                "lineage": {
                    **(own.get("lineage") or {}),
                    "fork": {
                        "parent_session_id": session_id,
                        "fork_point": None,
                        "kept_from": part["machine"],
                    },
                },
            }
        )
        for key in (PART_KEY, COMPLETE_KEY):
            store.meta.pop(key, None)
        store.flush()
    finally:
        store.close(update_status=False)
    if (pictures := artifacts_folder(path)).is_dir():
        shutil.move(pictures, artifacts_folder(target))
    place(path, target)
    store = SessionStore(target)
    try:
        push_index_update(store, get_session_index_default(listing_folder(target)))
    finally:
        store.close(update_status=False)


def _delete(path: Path) -> None:
    discard(path)
    shutil.rmtree(artifacts_folder(path), ignore_errors=True)


__all__ = ["PartKeeper"]
