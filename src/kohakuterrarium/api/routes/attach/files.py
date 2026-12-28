"""Expose workspace file operations through compatibility HTTP routes.

The handlers delegate filesystem policy and behavior to the Studio attachment
layer while preserving the URL shapes expected by existing frontend callers.
``node`` names the machine that holds the files; without it they are this server's.
With ``place`` they are those of another place where creatures of that machine work.
"""

import asyncio
from collections.abc import AsyncIterator, Callable, Mapping
from pathlib import Path
from typing import Any

from fastapi import Depends, Request

from kohakuterrarium.api.answers.file_answer import file_answer
from kohakuterrarium.api.auth.gates.page_folder import PageFolders
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.caller.account_folder import get_account_folder
from kohakuterrarium.api.caller.conversation_media import (
    ConversationMedia,
    get_conversation_media,
)
from kohakuterrarium.api.deps import get_service_factory
from kohakuterrarium.api.places.routes import place_for
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.schemas import (
    FileDelete,
    FileMkdir,
    FileRename,
    FileWrite,
    PageFolderOpen,
    PageFolderReach,
)
from kohakuterrarium.errors import InvalidRequestError, WorkspaceFileError
from kohakuterrarium.studio.attach.workspace import files as workspace_files
from kohakuterrarium.studio.attach.workspace import scoped as scoped_files
from kohakuterrarium.studio.attach.workspace.machine import NodeFiles, PlaceFiles
from kohakuterrarium.studio.attach.workspace.names import find_files
from kohakuterrarium.studio.attach.workspace.source import FileSource, file_here
from kohakuterrarium.terrarium.multi_node.service import HOST_NODE
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class _FilesHere:
    """The files of this server, as :class:`NodeFiles` offers those of another machine."""

    def __init__(self, paths: HostPaths) -> None:
        self._paths = paths
        self.limited = paths.limited

    async def _check(self, path: str, access: str = "read") -> None:
        await asyncio.to_thread(self._paths.check, path, access)

    async def _check_whole(self, path: str) -> None:
        """Whether all of ``path`` may go, and the entry itself when it is a link."""
        await self._check(path, "whole")
        folder = await asyncio.to_thread(workspace_files.folder_of_link, path)
        if folder is not None:
            await self._check(folder, "write")

    async def tree(self, root: str, depth: int) -> dict[str, Any]:
        await self._check(root)
        tree = await workspace_files.get_file_tree(root, depth)
        return await asyncio.to_thread(self._paths.prune, tree)

    async def browse(self, path: str | None) -> dict[str, Any]:
        if path:
            await self._check(path)
        if self.limited:
            listing = await workspace_files.browse_open_folders(
                path, self._paths.folders(), self._paths.refuses
            )
        else:
            listing = await workspace_files.browse_directories(path)
        return await asyncio.to_thread(self._paths.prune, listing)

    async def find(self, root: str, query: str) -> dict[str, Any]:
        await self._check(root)
        found = await find_files(root, query)
        return await asyncio.to_thread(self._paths.prune, found)

    async def read(self, path: str) -> dict[str, Any]:
        await self._check(path)
        return await workspace_files.read_file(path)

    async def open(self, path: str, within: str | None = None) -> FileSource:
        await self._check(path)
        found = await workspace_files.find_file(path, within)
        return await asyncio.to_thread(file_here, found)

    async def write(self, path: str, content: str) -> dict[str, Any]:
        await self._check(path, "write")
        return await workspace_files.write_file(path, content)

    async def rename(self, old_path: str, new_path: str) -> dict[str, Any]:
        await self._check_whole(old_path)
        await self._check(new_path, "write")
        return await workspace_files.rename_file(old_path, new_path)

    async def delete(self, path: str) -> dict[str, Any]:
        await self._check_whole(path)
        return await workspace_files.delete_file(path)

    async def mkdir(self, path: str) -> dict[str, Any]:
        await self._check(path, "write")
        return await workspace_files.make_directory(path)

    async def space(self, path: str) -> dict[str, Any]:
        await self._check(path, "write")
        return await workspace_files.free_space(path)

    async def upload(
        self, path: str, chunks: AsyncIterator[bytes], *, replace: bool
    ) -> dict[str, Any]:
        await self._check(path, "write")
        return await workspace_files.upload_file(path, chunks, replace=replace)


Files = _FilesHere | NodeFiles


def get_files(
    node: str = HOST_NODE,
    place: str = "",
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
    paths: HostPaths = Depends(get_host_paths),
) -> Files:
    """The files of the machine a request names, or of a ``place`` where its creatures
    work."""
    if place:
        found = place_for(place, paths)
        return PlaceFiles(service(), node, found.text)
    if node == HOST_NODE:
        return _FilesHere(paths)
    return NodeFiles(service(), node, private_closed=not paths.everything)


def _is_scoped(session: str | None, creature: str | None) -> bool:
    """Whether a read is on behalf of one creature; half a scope is an error."""
    if (session is None) != (creature is None) or "" in (session, creature):
        raise InvalidRequestError("session and creature must be given together")
    return session is not None


@router.get("/tree")
async def get_file_tree(root: str, depth: int = 1, files: Files = Depends(get_files)):
    """Return a bounded file tree for lazy branch expansion.

    The default depth of one lets callers request deeper branches only when the
    user expands them.
    """
    return await files.tree(root, depth)


@router.get("/find")
async def find_file(root: str, query: str = "", files: Files = Depends(get_files)):
    """Find files below a folder by a part of their name, the best match first."""
    return await files.find(root, query)


@router.get("/browse")
async def browse_directories(
    path: str | None = None,
    files: Files = Depends(get_files),
    folder: Path | None = Depends(get_account_folder),
):
    """Return browsable directories, on this server with the caller's own folder first.

    A limited account gets only the folders open to it, and none before it chose one.
    """
    listing = await files.browse(path)
    if folder is not None and isinstance(files, _FilesHere) and not files.limited:
        listing["roots"].insert(0, workspace_files.root_entry(folder))
    return listing


@router.get("/read")
async def read_file(
    path: str,
    session: str | None = None,
    creature: str | None = None,
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
    paths: HostPaths = Depends(get_host_paths),
    files: Files = Depends(get_files),
):
    """Read a file and return its content with metadata.

    With ``session`` and ``creature`` the file is read on the machine that runs that
    creature: ``path`` may be relative to its working directory, or an artifact URL of
    its session.
    """
    if not _is_scoped(session, creature):
        return await files.read(path)
    return await scoped_files.read_file(
        service(),
        session,
        creature,
        path,
        private_closed=not paths.everything,
        here=paths.places(),
    )


@router.get("/raw")
async def read_file_raw(
    request: Request,
    path: str,
    session: str | None = None,
    creature: str | None = None,
    download: bool = False,
    within: str | None = None,
    conversation: str | None = None,
    speaker: str = "",
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
    paths: HostPaths = Depends(get_host_paths),
    files: Files = Depends(get_files),
    media: ConversationMedia = Depends(get_conversation_media),
):
    """Serve a file's bytes with its media type; how ``file://`` media loads.

    ``session`` and ``creature`` name the reader as in :func:`read_file`; then only a
    ``download`` may be larger than what a page shows. A session that does not run gives
    the files below its folder, and what is not there comes from what it brought along.
    A file that does not lie ``within`` a folder is refused (empty: the working directory).
    ``conversation`` and ``speaker`` name the session and
    creature that show the file, so that it is read on their machine.
    """
    if conversation:
        return file_answer(
            await media.open(conversation, speaker, path), request.headers
        )
    if not _is_scoped(session, creature):
        return file_answer(await files.open(path, within), request.headers)
    limit = None if download else scoped_files.MAX_SHOWN_BYTES
    try:
        source = await scoped_files.open_file(
            service(),
            session,
            creature,
            path,
            limit=limit,
            within=within,
            private_closed=not paths.everything,
            here=paths.places(),
        )
    except WorkspaceFileError as exc:
        source = await media.instead(session, creature, path, exc, within)
        if limit is not None and source.size > limit:
            raise WorkspaceFileError("too_large", f"{path} is too large.") from None
    return file_answer(source, request.headers)


@router.post("/page-folder")
async def open_page_folder(
    req: PageFolderOpen, request: Request, node: str = HOST_NODE, place: str = ""
):
    """A key with which the page of a file reads what lies beside it.

    ``GET /beside/{key}/{name}`` then answers like :func:`read_file_raw` for this caller,
    without a login of its own.
    """
    reader = {"node": node, "place": place}
    if _is_scoped(req.session, req.creature):
        reader = {"session": req.session, "creature": req.creature}
    folders: PageFolders = request.app.state.page_folders
    return {"key": folders.open(request.scope, req.folder, reader)}


def _reads_here(reader: Mapping[str, str]) -> bool:
    """Whether ``reader`` of a page's folder reads this computer, for no creature."""
    is_other = reader.get("place") or reader.get("node", HOST_NODE) != HOST_NODE
    return "session" not in reader and not is_other


@router.post("/page-folder/{key}")
async def reach_from_page(
    key: str,
    req: PageFolderReach,
    request: Request,
    paths: HostPaths = Depends(get_host_paths),
):
    """Let the page with ``key`` also read ``paths``, files elsewhere that it names: their
    ``names`` below the key, in the same order. ``known`` is as in :func:`missed_beside`.

    A path that is closed to the caller is refused. For a page of a creature or of another
    machine a path names a file there; its read is judged for them.
    """
    folder = request.app.state.page_folders.find(key)
    if folder is None or _reads_here(folder.reader):
        for path in req.paths:
            await asyncio.to_thread(paths.check, path)
    if folder is None:
        return {"known": False, "names": []}
    folder.views += req.views
    return {"known": True, "names": [folder.reach(path) for path in req.paths]}


@router.get("/page-folder/{key}")
async def missed_beside(key: str, request: Request):
    """The names that a page asked for with ``key`` and that could not be read; ``known``
    is false for a key that this server does not have any more."""
    folder = request.app.state.page_folders.find(key)
    missed = folder.missed if folder is not None else {}
    names = [{"name": name, "code": code} for name, code in missed.items()]
    return {"known": folder is not None, "missed": names}


@router.get("/space")
async def get_free_space(path: str, files: Files = Depends(get_files)):
    """Return the free bytes of the disk that ``path`` is on or would be on."""
    return await files.space(path)


@router.post("/write")
async def write_file(req: FileWrite, files: Files = Depends(get_files)):
    """Write content to a file, creating parent directories if needed."""
    return await files.write(req.path, req.content)


@router.post("/upload")
async def upload_file(
    request: Request,
    path: str,
    replace: bool = False,
    session: str | None = None,
    creature: str | None = None,
    folder: str = "attachments",
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
    paths: HostPaths = Depends(get_host_paths),
    files: Files = Depends(get_files),
):
    """Save the request body, the bytes of one file, as ``path``.

    With ``session`` and ``creature`` ``path`` is a name: the file goes into
    ``folder`` of that creature's working directory (``.`` is the directory itself)
    under a name not taken yet, and the answer says where, on the machine that runs
    the creature.
    """
    if not _is_scoped(session, creature):
        return await files.upload(path, request.stream(), replace=replace)
    return await scoped_files.save_new_file(
        service(),
        session,
        creature,
        path,
        request.stream(),
        folder=folder,
        private_closed=not paths.everything,
        here=paths.places(),
    )


@router.post("/rename")
async def rename_file(req: FileRename, files: Files = Depends(get_files)):
    """Rename or move a file/directory."""
    return await files.rename(req.old_path, req.new_path)


@router.post("/delete")
async def delete_file(req: FileDelete, files: Files = Depends(get_files)):
    """Delete a file, or a directory with all it holds."""
    return await files.delete(req.path)


@router.post("/mkdir")
async def make_directory(req: FileMkdir, files: Files = Depends(get_files)):
    """Create a directory, including parent directories."""
    return await files.mkdir(req.path)
