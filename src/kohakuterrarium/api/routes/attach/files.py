"""Expose workspace file operations through compatibility HTTP routes.

The handlers delegate filesystem policy and behavior to the Studio attachment
layer while preserving the URL shapes expected by existing frontend callers.
"""

import asyncio
from collections.abc import Callable
from functools import partial
from pathlib import Path

from fastapi import APIRouter, Depends, Request, Response

from kohakuterrarium.api.account_folder import get_account_folder
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.content_headers import untrusted_content_headers
from kohakuterrarium.api.deps import get_service_factory
from kohakuterrarium.api.schemas import FileDelete, FileMkdir, FileRename, FileWrite
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.attach.workspace import files as workspace_files
from kohakuterrarium.studio.attach.workspace import scoped as scoped_files
from kohakuterrarium.terrarium.service.service import TerrariumService

router = APIRouter()


def _check_here(paths: HostPaths, use: str = "read") -> scoped_files.PathCheck | None:
    """The check of this server; for a limited account the machine of the file has it."""
    return None if paths.limited else partial(paths.check, access=use)


def _is_scoped(session: str | None, creature: str | None) -> bool:
    """Whether a read is confined to one creature; half a scope is an error."""
    if (session is None) != (creature is None) or "" in (session, creature):
        raise InvalidRequestError("session and creature must be given together")
    return session is not None


@router.get("/tree")
async def get_file_tree(
    root: str, depth: int = 1, paths: HostPaths = Depends(get_host_paths)
):
    """Return a bounded file tree for lazy branch expansion.

    The default depth of one lets callers request deeper branches only when the
    user expands them.
    """
    await asyncio.to_thread(paths.check, root)
    tree = await workspace_files.get_file_tree(root, depth)
    return await asyncio.to_thread(paths.prune, tree)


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
):
    """Read a file and return its content with metadata.

    With ``session`` and ``creature`` the read is confined to that creature's
    working directory and its session's artifacts, and ``path`` may be relative.
    """
    if _is_scoped(session, creature):
        return await scoped_files.read_file(
            service(), session, creature, path, check=_check_here(paths)
        )
    await asyncio.to_thread(paths.check, path)
    return await workspace_files.read_file(path)


@router.get("/raw")
async def read_file_raw(
    path: str,
    session: str | None = None,
    creature: str | None = None,
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
    paths: HostPaths = Depends(get_host_paths),
):
    """Serve a file's bytes with its media type; how ``file://`` media loads.

    ``session`` and ``creature`` confine the read as in :func:`read_file`.
    """
    if _is_scoped(session, creature):
        data, media_type = await scoped_files.read_file_raw(
            service(), session, creature, path, check=_check_here(paths)
        )
    else:
        await asyncio.to_thread(paths.check, path)
        data, media_type = await workspace_files.read_file_raw(path)
    return Response(
        content=data,
        media_type=media_type,
        headers=untrusted_content_headers(media_type),
    )


@router.post("/write")
async def write_file(req: FileWrite, paths: HostPaths = Depends(get_host_paths)):
    """Write content to a file, creating parent directories if needed."""
    await asyncio.to_thread(paths.check, req.path, "write")
    return await workspace_files.write_file(req.path, req.content)


@router.post("/upload")
async def upload_file(
    request: Request,
    path: str,
    replace: bool = False,
    session: str | None = None,
    creature: str | None = None,
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
    paths: HostPaths = Depends(get_host_paths),
):
    """Save the request body, the bytes of one file, as ``path``.

    With ``session`` and ``creature`` the file is an attachment of a message:
    ``path`` is its name, and the answer says where it was saved.
    """
    if _is_scoped(session, creature):
        return await scoped_files.save_attachment(
            service(),
            session,
            creature,
            path,
            request.stream(),
            check=_check_here(paths, "write"),
        )
    await asyncio.to_thread(paths.check, path, "write")
    return await workspace_files.upload_file(path, request.stream(), replace=replace)


@router.post("/rename")
async def rename_file(req: FileRename, paths: HostPaths = Depends(get_host_paths)):
    """Rename or move a file/directory."""
    await asyncio.to_thread(paths.check, req.old_path, "whole")
    await asyncio.to_thread(paths.check, req.new_path, "write")
    return await workspace_files.rename_file(req.old_path, req.new_path)


@router.post("/delete")
async def delete_file(req: FileDelete, paths: HostPaths = Depends(get_host_paths)):
    """Delete a file, or a directory with all it holds."""
    await asyncio.to_thread(paths.check, req.path, "whole")
    return await workspace_files.delete_file(req.path)


@router.post("/mkdir")
async def make_directory(req: FileMkdir, paths: HostPaths = Depends(get_host_paths)):
    """Create a directory, including parent directories."""
    await asyncio.to_thread(paths.check, req.path, "write")
    return await workspace_files.make_directory(req.path)
