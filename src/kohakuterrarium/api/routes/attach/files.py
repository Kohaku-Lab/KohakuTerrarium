"""Expose workspace file operations through compatibility HTTP routes.

The handlers delegate filesystem policy and behavior to the Studio attachment
layer while preserving the URL shapes expected by existing frontend callers.
"""

from collections.abc import Callable

from fastapi import APIRouter, Depends, Response

from kohakuterrarium.api.content_headers import untrusted_content_headers
from kohakuterrarium.api.deps import get_service_factory
from kohakuterrarium.api.schemas import FileDelete, FileMkdir, FileRename, FileWrite
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.attach.workspace import files as workspace_files
from kohakuterrarium.studio.attach.workspace import scoped as scoped_files
from kohakuterrarium.terrarium.service.service import TerrariumService

router = APIRouter()


def _is_scoped(session: str | None, creature: str | None) -> bool:
    """Whether a read is confined to one creature; half a scope is an error."""
    if (session is None) != (creature is None) or "" in (session, creature):
        raise InvalidRequestError("session and creature must be given together")
    return session is not None


@router.get("/tree")
async def get_file_tree(root: str, depth: int = 1):
    """Return a bounded file tree for lazy branch expansion.

    The default depth of one lets callers request deeper branches only when the
    user expands them.
    """
    return await workspace_files.get_file_tree(root, depth)


@router.get("/browse")
async def browse_directories(path: str | None = None):
    """Return browsable directories under the local filesystem."""
    return await workspace_files.browse_directories(path)


@router.get("/read")
async def read_file(
    path: str,
    session: str | None = None,
    creature: str | None = None,
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
):
    """Read a file and return its content with metadata.

    With ``session`` and ``creature`` the read is confined to that creature's
    working directory and its session's artifacts, and ``path`` may be relative.
    """
    if _is_scoped(session, creature):
        return await scoped_files.read_file(service(), session, creature, path)
    return await workspace_files.read_file(path)


@router.get("/raw")
async def read_file_raw(
    path: str,
    session: str | None = None,
    creature: str | None = None,
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
):
    """Serve a file's bytes with its media type; how ``file://`` media loads.

    ``session`` and ``creature`` confine the read as in :func:`read_file`.
    """
    if _is_scoped(session, creature):
        data, media_type = await scoped_files.read_file_raw(
            service(), session, creature, path
        )
    else:
        data, media_type = await workspace_files.read_file_raw(path)
    return Response(
        content=data,
        media_type=media_type,
        headers=untrusted_content_headers(media_type),
    )


@router.post("/write")
async def write_file(req: FileWrite):
    """Write content to a file, creating parent directories if needed."""
    return await workspace_files.write_file(req.path, req.content)


@router.post("/rename")
async def rename_file(req: FileRename):
    """Rename or move a file/directory."""
    return await workspace_files.rename_file(req.old_path, req.new_path)


@router.post("/delete")
async def delete_file(req: FileDelete):
    """Delete a file or empty directory."""
    return await workspace_files.delete_file(req.path)


@router.post("/mkdir")
async def make_directory(req: FileMkdir):
    """Create a directory, including parent directories."""
    return await workspace_files.make_directory(req.path)
