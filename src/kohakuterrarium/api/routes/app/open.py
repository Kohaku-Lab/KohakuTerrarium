"""Files the desktop shell was asked to open (a double-clicked session file)."""

import asyncio
from pathlib import Path

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.auth.dependencies import verify_admin_token
from kohakuterrarium.api.deps import resolve_request_session_dir
from kohakuterrarium.api.routes.persistence.resume.coordinator import detachable
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.persistence.files.bring_in import (
    SessionImportError,
    import_session_file,
)

router = Router()


class OpenSessionRequest(BaseModel):
    path: str


@router.post("/open-session", dependencies=[Depends(verify_admin_token)])
@detachable
async def open_session(
    body: OpenSessionRequest, session_dir: Path = Depends(resolve_request_session_dir)
) -> dict[str, str]:
    """Make a ``.kohakutr`` file of the server's machine available as a saved session."""
    try:
        name = await asyncio.to_thread(
            import_session_file, Path(body.path), session_dir
        )
    except SessionImportError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"session_name": name}
