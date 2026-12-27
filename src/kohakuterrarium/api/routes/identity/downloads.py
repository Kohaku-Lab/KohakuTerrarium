"""Where KT downloads from: ``GET`` / ``PUT /api/settings/downloads``."""

import asyncio
from typing import Any

from fastapi import Depends, HTTPException

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.studio.identity.downloads import load_downloads, save_downloads

router = Router()


@router.get("/downloads")
async def get_download_sources() -> dict[str, Any]:
    """``kind``, the addresses of one's own, and what comes from elsewhere here now."""
    return await asyncio.to_thread(load_downloads)


@router.put("/downloads", dependencies=[Depends(verify_admin_token)])
async def put_download_sources(body: dict[str, Any]) -> dict[str, Any]:
    """Store ``kind`` and ``own``; null brings the default back."""
    values = {key: body[key] for key in ("kind", "own") if key in body}
    try:
        return await asyncio.to_thread(save_downloads, values)
    except ConfigError as exc:
        raise HTTPException(400, str(exc)) from exc
