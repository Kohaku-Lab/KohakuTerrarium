"""Take in a session that somebody else saved: a session file sent by the browser."""

import shutil
import tempfile
from collections.abc import AsyncIterable
from pathlib import Path

from fastapi import Depends, HTTPException, Request

from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.persistence.files.bring_in import (
    SessionImportError,
    import_upload,
)
from kohakuterrarium.utils.deferred import deferred_module

aiofiles = deferred_module("aiofiles")
router = Router()


@router.post("/import")
async def import_session(
    request: Request,
    name: str = "",
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, str]:
    """Save the session in the body: a session file, or the archive of one with pictures.

    ``name`` is what the file was called. The answer has the ``name`` of the new session;
    a file that is no session is refused with 400.
    """
    folder = Path(await run_in_persistence_executor(tempfile.mkdtemp, "", "kt-import-"))
    try:
        upload = folder / "upload"
        await _write(upload, request.stream())
        saved = await run_in_persistence_executor(
            import_upload, upload, name, folders.own
        )
    except SessionImportError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        await run_in_persistence_executor(shutil.rmtree, folder, True)
    return {"name": saved}


async def _write(path: Path, pieces: AsyncIterable[bytes]) -> None:
    async with aiofiles.open(path, "wb") as file:
        async for piece in pieces:
            await file.write(piece)


__all__ = ["router"]
