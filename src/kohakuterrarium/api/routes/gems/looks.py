"""The looks the caller's account has made for its Gems, and one in the making."""

import asyncio
from typing import Any

from fastapi import Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.requests import Request

from kohakuterrarium.api.answers.content_headers import untrusted_content_headers
from kohakuterrarium.api.managers.keeper import AccountManagers
from kohakuterrarium.api.routes.gems.gems import get_gems
from kohakuterrarium.api.routing import Router
from kohakuterrarium.looks.made import MadeLooks, limits, looks_folder
from kohakuterrarium.utils.media_types import media_type

router = Router()


class KeepBody(BaseModel):
    draft: str
    name: str


async def get_looks(gems: AccountManagers = Depends(get_gems)) -> MadeLooks:
    """Dependency: the looks of the caller's account."""
    folders = await asyncio.to_thread(gems.session_dirs)
    return MadeLooks([looks_folder(folder) for folder in folders])


async def _content(request: Request, most: int) -> bytes:
    """The body of a request; reading ends soon after ``most`` bytes."""
    content = bytearray()
    async for part in request.stream():
        content += part
        if len(content) > most:
            break
    return bytes(content)


@router.get("")
async def list_looks(looks: MadeLooks = Depends(get_looks)) -> dict[str, Any]:
    """The looks, and the limits for the files of a new one."""
    return {"looks": await asyncio.to_thread(looks.all), "limits": limits.shown()}


@router.post("")
async def keep_look(
    body: KeepBody, looks: MadeLooks = Depends(get_looks)
) -> dict[str, Any]:
    """Make a look of a draft."""
    return await asyncio.to_thread(looks.keep, body.draft, body.name)


@router.post("/drafts")
async def begin_draft(
    request: Request, looks: MadeLooks = Depends(get_looks)
) -> dict[str, Any]:
    """Begin a look; the body is a zip file with its pictures, or empty.

    What is wrong with the file or a picture stands in the answer as ``fault``.
    """
    package = await _content(request, limits.PACKAGE_BYTES)
    return await asyncio.to_thread(looks.drafts.begin, package or None)


@router.put("/drafts/{draft}/{part}")
async def put_picture(
    draft: str,
    part: str,
    request: Request,
    name: str = "",
    looks: MadeLooks = Depends(get_looks),
) -> dict[str, Any]:
    """Take the body as one picture of a draft; ``name`` is that of its file."""
    content = await _content(request, limits.PICTURE_BYTES)
    return await asyncio.to_thread(looks.drafts.put, draft, part, name, content)


@router.delete("/drafts/{draft}/{part}")
async def drop_picture(
    draft: str, part: str, looks: MadeLooks = Depends(get_looks)
) -> dict[str, Any]:
    return await asyncio.to_thread(looks.drafts.drop, draft, part)


@router.delete("/{look}")
async def remove_look(
    look: str, gems: AccountManagers = Depends(get_gems)
) -> dict[str, Any]:
    """Remove a look; ``gems`` names the new one of each Gems that had it."""
    return {"gems": await gems.ask("remove_look", look=look)}


@router.get("/{look}/{picture}.webp")
async def look_picture(
    look: str, picture: str, looks: MadeLooks = Depends(get_looks)
) -> FileResponse:
    """One picture of a look or a draft: ``still``, ``face`` or the sheet of a loop."""
    path = await asyncio.to_thread(looks.picture, look, picture)
    kind = media_type(path)
    return FileResponse(
        path,
        media_type=kind,
        headers={
            **untrusted_content_headers(kind),
            "Cache-Control": "private, max-age=86400",
        },
    )
