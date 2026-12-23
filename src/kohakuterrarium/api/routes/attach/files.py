"""Expose workspace file operations through compatibility HTTP routes.

The handlers delegate filesystem policy and behavior to the Studio attachment
layer while preserving the URL shapes expected by existing frontend callers.
``node`` names the machine that holds the files; without it they are this server's.
"""

import asyncio
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import FileResponse, StreamingResponse

from kohakuterrarium.api.account_folder import get_account_folder
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.content_headers import untrusted_content_headers
from kohakuterrarium.api.deps import get_service_factory
from kohakuterrarium.api.schemas import FileDelete, FileMkdir, FileRename, FileWrite
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.attach.workspace import files as workspace_files
from kohakuterrarium.studio.attach.workspace import scoped as scoped_files
from kohakuterrarium.studio.attach.workspace.machine import NodeFiles
from kohakuterrarium.studio.attach.workspace.source import FileSource, file_here
from kohakuterrarium.terrarium.multi_node.service import HOST_NODE
from kohakuterrarium.terrarium.service.service import TerrariumService

router = APIRouter()


class _FilesHere:
    """The files of this server, as :class:`NodeFiles` offers those of another machine."""

    def __init__(self, paths: HostPaths) -> None:
        self._paths = paths

    async def _check(self, path: str, access: str = "read") -> None:
        await asyncio.to_thread(self._paths.check, path, access)

    async def tree(self, root: str, depth: int) -> dict[str, Any]:
        await self._check(root)
        tree = await workspace_files.get_file_tree(root, depth)
        return await asyncio.to_thread(self._paths.prune, tree)

    async def read(self, path: str) -> dict[str, Any]:
        await self._check(path)
        return await workspace_files.read_file(path)

    async def open(self, path: str) -> FileSource:
        await self._check(path)
        found = await workspace_files.find_file(path)
        return await asyncio.to_thread(file_here, found)

    async def write(self, path: str, content: str) -> dict[str, Any]:
        await self._check(path, "write")
        return await workspace_files.write_file(path, content)

    async def rename(self, old_path: str, new_path: str) -> dict[str, Any]:
        await self._check(old_path, "whole")
        await self._check(new_path, "write")
        return await workspace_files.rename_file(old_path, new_path)

    async def delete(self, path: str) -> dict[str, Any]:
        await self._check(path, "whole")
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


def get_files(
    node: str = HOST_NODE,
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
    paths: HostPaths = Depends(get_host_paths),
) -> _FilesHere | NodeFiles:
    """The files of the machine a request names."""
    if node == HOST_NODE:
        return _FilesHere(paths)
    return NodeFiles(service(), node, private_closed=not paths.everything)


def _is_scoped(session: str | None, creature: str | None) -> bool:
    """Whether a read is confined to one creature; half a scope is an error."""
    if (session is None) != (creature is None) or "" in (session, creature):
        raise InvalidRequestError("session and creature must be given together")
    return session is not None


@router.get("/tree")
async def get_file_tree(
    root: str, depth: int = 1, files: _FilesHere | NodeFiles = Depends(get_files)
):
    """Return a bounded file tree for lazy branch expansion.

    The default depth of one lets callers request deeper branches only when the
    user expands them.
    """
    return await files.tree(root, depth)


def _open_listing(listing: dict, paths: HostPaths) -> dict:
    """``listing`` with the open folders as its roots and no way above them."""
    listing["roots"] = [workspace_files.root_entry(path) for path in paths.folders()]
    if listing["parent"] and paths.refuses(listing["parent"]):
        listing["parent"] = None
    return paths.prune(listing)


@router.get("/browse")
async def browse_directories(
    path: str | None = None,
    paths: HostPaths = Depends(get_host_paths),
    folder: Path | None = Depends(get_account_folder),
):
    """Return browsable directories, with the caller's own folder first among the roots.

    A limited account gets only the folders open to it, and none before it chose one.
    """
    if path:
        await asyncio.to_thread(paths.check, path)
    if paths.limited:
        listing = {"current": None, "parent": None, "directories": []}
        if path:
            listing = await workspace_files.browse_directories(path)
        return await asyncio.to_thread(_open_listing, listing, paths)
    listing = await workspace_files.browse_directories(path)
    if folder is not None:
        listing["roots"].insert(0, workspace_files.root_entry(folder))
    return await asyncio.to_thread(paths.prune, listing)


@router.get("/read")
async def read_file(
    path: str,
    session: str | None = None,
    creature: str | None = None,
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
    paths: HostPaths = Depends(get_host_paths),
    files: _FilesHere | NodeFiles = Depends(get_files),
):
    """Read a file and return its content with metadata.

    With ``session`` and ``creature`` the read is confined to that creature's
    working directory and its session's artifacts, on the machine that runs it, and
    ``path`` may be relative.
    """
    if not _is_scoped(session, creature):
        return await files.read(path)
    return await scoped_files.read_file(
        service(),
        session,
        creature,
        path,
        check=paths.check,
        private_closed=not paths.everything,
    )


def _sent(source: FileSource) -> Response:
    """The bytes of ``source`` as they are read."""
    headers = untrusted_content_headers(source.media_type)
    if source.path is not None:
        return FileResponse(source.path, media_type=source.media_type, headers=headers)
    headers["Content-Length"] = str(source.size)
    return StreamingResponse(
        source.parts, media_type=source.media_type, headers=headers
    )


@router.get("/raw")
async def read_file_raw(
    path: str,
    session: str | None = None,
    creature: str | None = None,
    download: bool = False,
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
    paths: HostPaths = Depends(get_host_paths),
    files: _FilesHere | NodeFiles = Depends(get_files),
):
    """Serve a file's bytes with its media type; how ``file://`` media loads.

    ``session`` and ``creature`` confine the read as in :func:`read_file`; then only
    a ``download`` may be larger than what a page shows.
    """
    if not _is_scoped(session, creature):
        return _sent(await files.open(path))
    source = await scoped_files.open_file(
        service(),
        session,
        creature,
        path,
        limit=None if download else scoped_files.MAX_SHOWN_BYTES,
        check=paths.check,
        private_closed=not paths.everything,
    )
    return _sent(source)


@router.get("/space")
async def get_free_space(path: str, files: _FilesHere | NodeFiles = Depends(get_files)):
    """Return the free bytes of the disk that ``path`` is on or would be on."""
    return await files.space(path)


@router.post("/write")
async def write_file(
    req: FileWrite, files: _FilesHere | NodeFiles = Depends(get_files)
):
    """Write content to a file, creating parent directories if needed."""
    return await files.write(req.path, req.content)


@router.post("/upload")
async def upload_file(
    request: Request,
    path: str,
    replace: bool = False,
    session: str | None = None,
    creature: str | None = None,
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
    paths: HostPaths = Depends(get_host_paths),
    files: _FilesHere | NodeFiles = Depends(get_files),
):
    """Save the request body, the bytes of one file, as ``path``.

    With ``session`` and ``creature`` the file is an attachment of a message:
    ``path`` is its name, and the answer says where it was saved, on the machine
    that runs the creature.
    """
    if not _is_scoped(session, creature):
        return await files.upload(path, request.stream(), replace=replace)
    return await scoped_files.save_attachment(
        service(),
        session,
        creature,
        path,
        request.stream(),
        check=lambda target: paths.check(target, "write"),
        private_closed=not paths.everything,
    )


@router.post("/rename")
async def rename_file(
    req: FileRename, files: _FilesHere | NodeFiles = Depends(get_files)
):
    """Rename or move a file/directory."""
    return await files.rename(req.old_path, req.new_path)


@router.post("/delete")
async def delete_file(
    req: FileDelete, files: _FilesHere | NodeFiles = Depends(get_files)
):
    """Delete a file, or a directory with all it holds."""
    return await files.delete(req.path)


@router.post("/mkdir")
async def make_directory(
    req: FileMkdir, files: _FilesHere | NodeFiles = Depends(get_files)
):
    """Create a directory, including parent directories."""
    return await files.mkdir(req.path)
