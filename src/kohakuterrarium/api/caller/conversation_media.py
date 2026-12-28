"""Find a file that a conversation shows by its path, on the machine the path is from."""

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import Depends

from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service_factory
from kohakuterrarium.errors import KTError, WorkspaceFileError
from kohakuterrarium.llm.media.reference import artifact_reference
from kohakuterrarium.llm.media.stored import (
    artifacts_folder,
    carried_file,
    resolve_artifact_file,
)
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.studio.attach.session_creature import (
    find_session_creature,
    find_spoken_to,
)
from kohakuterrarium.studio.attach.workspace.files import find_file
from kohakuterrarium.studio.attach.workspace.machine import NodeFiles, PlaceFiles
from kohakuterrarium.studio.attach.workspace.source import FileSource, file_here
from kohakuterrarium.studio.node.sessions.here import paths_here
from kohakuterrarium.studio.persistence.giving.files import path_kind, place_below
from kohakuterrarium.studio.persistence.resume.folders import (
    require_here,
    saved_folder_of,
)
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.multi_node.service import HOST_NODE
from kohakuterrarium.terrarium.service.service import TerrariumService


class ConversationMedia:
    """The files one caller may see in conversations.

    A path means the disk of the machine that runs the creature, or ran the session
    last; that of another computer when its tools work there. The copy that came along
    when the session moved goes before it.
    """

    def __init__(
        self,
        service: Callable[[], TerrariumService],
        folders: SessionFolders,
        paths: HostPaths,
    ) -> None:
        self._service = service
        self._folders = folders
        self._paths = paths

    async def open(
        self, session: str, creature: str, path: str, within: str | None = None
    ) -> FileSource:
        """The file ``path`` in what ``creature`` of ``session`` wrote or saw.

        One that does not lie ``within`` a folder, given by its whole path, is refused.
        """
        service = self._service()
        graph_id, node = await self._place(service, session, creature)
        carried = await asyncio.to_thread(self._carried, graph_id, path)
        if carried is not None:
            return await asyncio.to_thread(file_here, carried)
        if place := await self._other_place(service, session, creature, path):
            return await PlaceFiles(service, node, place).open(path, within)
        if node == HOST_NODE:
            await asyncio.to_thread(self._paths.check, path, "read")
            return await asyncio.to_thread(file_here, await find_file(path, within))
        if node not in service.connected_nodes():
            raise WorkspaceFileError(
                "away", f"This file is on {node}, which is not connected"
            )
        files = NodeFiles(service, node, private_closed=not self._paths.everything)
        return await files.open(path, within)

    async def instead(
        self,
        session: str,
        creature: str,
        path: str,
        refused: WorkspaceFileError,
        within: str | None = None,
    ) -> FileSource:
        """The file ``path`` that a running ``creature`` did not give, for ``refused``.

        When it does not run, the one below the folder that it worked in; else what came
        along with the session, or an artifact of it. Without any the refusal is raised.
        """
        if refused.code == "not_running":
            try:
                if found := await self._where_it_worked(
                    session, creature, path, within
                ):
                    return found
            except WorkspaceFileError as exc:
                refused = exc
        info = await find_session_creature(self._service(), session, creature)
        name = info.name if info else creature
        if kept := await asyncio.to_thread(self._kept, session, name, path):
            return await asyncio.to_thread(file_here, kept)
        raise refused

    async def _where_it_worked(
        self, session: str, creature: str, path: str, within: str | None
    ) -> FileSource | None:
        saved = await asyncio.to_thread(self._folders.exact, session)
        if saved is None:
            return None
        folder = await asyncio.to_thread(saved_folder_of, saved, creature)
        if not folder or not (place := place_below(folder, path)):
            return None
        whole = path_kind(folder)
        if within is not None:
            within = str(whole(folder, place_below(folder, within) or ""))
        return await self.open(session, creature, str(whole(folder, place)), within)

    def _kept(self, session: str, creature: str, path: str) -> Path | None:
        if (saved := self._file_of(session)) is None:
            return None
        own = artifacts_folder(saved)
        try:
            reference = artifact_reference(path)
            if reference is not None:
                return resolve_artifact_file(own, reference[1])
        except (KTError, ValueError):
            return None
        return carried_file(own, path, creature)

    async def _place(
        self, service: Any, session: str, creature: str
    ) -> tuple[str, str]:
        """The creature's own session within a team, and the machine it belongs to."""
        if not hasattr(service, "connected_nodes"):
            return session, HOST_NODE
        found = creature and await find_session_creature(service, session, creature)
        if found:
            session = found.graph_id
        elif creature and (away := service.place_away(session, creature)):
            return away
        if service.is_here(graph_id=session):
            return session, HOST_NODE
        mirror, owner = service.mirror, ""
        if mirror is not None:
            owner = await asyncio.to_thread(mirror.owner_of, session)
        meta = lifecycle.meta_for(service).get(session) or {}
        return session, owner or meta.get("on_node") or HOST_NODE

    async def _other_place(
        self, service: Any, session: str, creature: str, path: str
    ) -> str:
        """The place at which the tools of the creature work; empty for the computer it
        lives on, when the record of the session says that ``path`` is one of there."""
        found = None
        if creature:
            found = await find_session_creature(service, session, creature)
        found = found or await find_spoken_to(service, session)
        if found is not None and found.works_at:
            return found.works_at["written"]
        if (saved := await asyncio.to_thread(self._file_of, session)) is not None:
            await asyncio.to_thread(require_here, saved, creature, path)
        return ""

    def _carried(self, graph_id: str, path: str) -> Path | None:
        saved = self._file_of(graph_id)
        return saved and carried_file(artifacts_folder(saved), path)

    def _file_of(self, session: str) -> Path | None:
        """The file of a session by its name, or by its id while it runs here."""
        running = paths_here(self._service()).get(session)
        name = normalize_session_stem(running) if running else session
        return self._folders.exact(name)


def get_conversation_media(
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
    folders: SessionFolders = Depends(get_session_folders),
    paths: HostPaths = Depends(get_host_paths),
) -> ConversationMedia:
    """Dependency: the :class:`ConversationMedia` of the request's caller."""
    return ConversationMedia(service, folders, paths)


__all__ = ["ConversationMedia", "get_conversation_media"]
