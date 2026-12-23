"""Find a file that a conversation shows by its path, on the machine the path is from."""

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import Depends, Request

from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.deps import get_service_factory
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.session.store.records.artifacts import (
    artifacts_folder,
    carried_name,
)
from kohakuterrarium.studio.attach.session_creature import find_session_creature
from kohakuterrarium.studio.attach.workspace.files import find_file
from kohakuterrarium.studio.attach.workspace.machine import NodeFiles
from kohakuterrarium.studio.attach.workspace.source import FileSource, file_here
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
        mirror: Any,
        folders: SessionFolders,
        paths: HostPaths,
    ) -> None:
        self._service = service
        self._mirror = mirror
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
        owner = await asyncio.to_thread(self._owner, session)
        meta = lifecycle.meta_for(service).get(session) or {}
        return session, owner or meta.get("on_node") or HOST_NODE

    def _owner(self, graph_id: str) -> str:
        return self._mirror.owner_of(graph_id) if self._mirror is not None else ""

    def _carried(self, graph_id: str, path: str) -> Path | None:
        saved = self._folders.exact(graph_id)
        if saved is None:
            return None
        found = artifacts_folder(saved) / carried_name(path)
        return found if found.is_file() else None


def get_conversation_media(
    request: Request,
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
    folders: SessionFolders = Depends(get_session_folders),
    paths: HostPaths = Depends(get_host_paths),
) -> ConversationMedia:
    """Dependency: the :class:`ConversationMedia` of the request's caller."""
    mirror = getattr(request.app.state, "session_mirror", None)
    return ConversationMedia(service, mirror, folders, paths)


__all__ = ["ConversationMedia", "get_conversation_media"]
