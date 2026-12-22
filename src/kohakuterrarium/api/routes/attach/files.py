"""Expose workspace file operations through compatibility HTTP routes.

The handlers delegate filesystem policy and behavior to the Studio attachment
layer while preserving the URL shapes expected by existing frontend callers.
"""

import asyncio

from fastapi import APIRouter, Depends, Response

from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.schemas import FileDelete, FileMkdir, FileRename, FileWrite
from kohakuterrarium.studio.attach.workspace import files as workspace_files

router = APIRouter()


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


@router.get("/browse")
async def browse_directories(
    path: str | None = None, paths: HostPaths = Depends(get_host_paths)
):
    """Return browsable directories under the local filesystem."""
    if path:
        await asyncio.to_thread(paths.check, path)
    listing = await workspace_files.browse_directories(path)
    return await asyncio.to_thread(paths.prune, listing)


@router.get("/read")
async def read_file(path: str, paths: HostPaths = Depends(get_host_paths)):
    """Read a file and return its content with metadata."""
    await asyncio.to_thread(paths.check, path)
    return await workspace_files.read_file(path)


@router.get("/raw")
async def read_file_raw(path: str, paths: HostPaths = Depends(get_host_paths)):
    """Serve a file's bytes with its media type; how ``file://`` media loads."""
    await asyncio.to_thread(paths.check, path)
    data, media_type = await workspace_files.read_file_raw(path)
    return Response(content=data, media_type=media_type)


@router.post("/write")
async def write_file(req: FileWrite, paths: HostPaths = Depends(get_host_paths)):
    """Write content to a file, creating parent directories if needed."""
    await asyncio.to_thread(paths.check, req.path, "write")
    return await workspace_files.write_file(req.path, req.content)


@router.post("/rename")
async def rename_file(req: FileRename, paths: HostPaths = Depends(get_host_paths)):
    """Rename or move a file/directory."""
    await asyncio.to_thread(paths.check, req.old_path, "whole")
    await asyncio.to_thread(paths.check, req.new_path, "write")
    return await workspace_files.rename_file(req.old_path, req.new_path)


@router.post("/delete")
async def delete_file(req: FileDelete, paths: HostPaths = Depends(get_host_paths)):
    """Delete a file or empty directory."""
    await asyncio.to_thread(paths.check, req.path, "whole")
    return await workspace_files.delete_file(req.path)


@router.post("/mkdir")
async def make_directory(req: FileMkdir, paths: HostPaths = Depends(get_host_paths)):
    """Create a directory, including parent directories."""
    await asyncio.to_thread(paths.check, req.path, "write")
    return await workspace_files.make_directory(req.path)
