"""Find a file that a conversation shows by its path, on the machine the path is from."""

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import Depends

from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.deps import get_service_factory
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.session.given import GIVEN_KEY, given_in, is_only_a_pearl
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store.records.artifacts import (
    artifacts_folder,
    carried_name,
)
from kohakuterrarium.studio.attach.session_creature import find_session_creature
from kohakuterrarium.studio.attach.workspace.files import find_file
from kohakuterrarium.studio.attach.workspace.machine import NodeFiles
from kohakuterrarium.studio.attach.workspace.source import FileSource, file_here
from kohakuterrarium.studio.node.sessions.here import paths_here
from kohakuterrarium.studio.persistence.giving.files import (
    kept_file,
    path_kind,
    place_below,
)
from kohakuterrarium.studio.persistence.saved_folders import saved_folder_of
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.multi_node.service import HOST_NODE
from kohakuterrarium.terrarium.service.service import TerrariumService


class ConversationMedia:
    """The files one caller may see in conversations.

    A path means the disk of the machine that runs the creature, or ran the session
    last. The copy that came along when the session moved goes before it.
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

    async def open(self, session: str, creature: str, path: str) -> FileSource:
        """The file ``path`` in what ``creature`` of ``session`` wrote or saw."""
        service = self._service()
        graph_id, node = await self._place(service, session, creature)
        carried = await asyncio.to_thread(self._carried, graph_id, path)
        if carried is not None:
            return await asyncio.to_thread(file_here, carried)
        if node == HOST_NODE:
            await asyncio.to_thread(self._paths.check, path, "read")
            return await asyncio.to_thread(file_here, await find_file(path))
        if node not in service.connected_nodes():
            raise WorkspaceFileError(
                "away", f"This file is on {node}, which is not connected"
            )
        files = NodeFiles(service, node, private_closed=not self._paths.everything)
        return await files.open(path)

    async def open_in_folder(
        self, session: str, creature: str, name: str
    ) -> FileSource | None:
        """:meth:`find_in_folder` without the place."""
        found = await self.find_in_folder(session, creature, name)
        return found and found[1]

    async def find_in_folder(
        self, session: str, creature: str, name: str
    ) -> tuple[str, FileSource] | None:
        """The file ``name`` below the folder the saved ``creature`` worked in.

        With its place there. What somebody gave has those that its pearls show with it,
        for when the folder has none. ``None`` for a name that leads elsewhere and for an
        unknown creature.
        """
        saved = await asyncio.to_thread(self._folders.exact, session)
        if saved is None:
            return None
        meta = await asyncio.to_thread(read_session_meta, saved, keys=(GIVEN_KEY,))
        if is_only_a_pearl(meta):
            return await self._kept(saved, creature, name)
        folder = await asyncio.to_thread(saved_folder_of, saved, creature)
        place = folder and place_below(folder, name)
        if not place:
            return None
        path = path_kind(folder)(folder, place)
        try:
            return place, await self.open(session, creature, str(path))
        except WorkspaceFileError:
            kept = given_in(meta) and await self._kept(saved, creature, name)
            if not kept:
                raise
            return kept

    async def came_along(
        self, session: str, creature: str, name: str
    ) -> FileSource | None:
        """The file ``name`` that a running ``session`` got with its pearls, if any."""
        service = self._service()
        saved = paths_here(service).get(session)
        if saved is None:
            return None
        info = await find_session_creature(service, session, creature)
        found = await self._kept(saved, info.name if info else creature, name)
        return found[1] if found else None

    @staticmethod
    async def _kept(
        saved: Path, creature: str, name: str
    ) -> tuple[str, FileSource] | None:
        file = await asyncio.to_thread(kept_file, saved, creature, name)
        if file is None:
            return None
        return place_below("", name), await asyncio.to_thread(file_here, file)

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

    def _carried(self, graph_id: str, path: str) -> Path | None:
        saved = self._folders.exact(graph_id)
        if saved is None:
            return None
        found = artifacts_folder(saved) / carried_name(path)
        return found if found.is_file() else None


def get_conversation_media(
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
    folders: SessionFolders = Depends(get_session_folders),
    paths: HostPaths = Depends(get_host_paths),
) -> ConversationMedia:
    """Dependency: the :class:`ConversationMedia` of the request's caller."""
    return ConversationMedia(service, folders, paths)


__all__ = ["ConversationMedia", "get_conversation_media"]
