"""Spawn limits of the whole KT: ``GET`` / ``PUT /api/settings/spawn``."""

import asyncio
from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.deps import live_services
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.studio.node.sessions.here import ask_here, directory_of
from kohakuterrarium.terrarium.spawn.settings import load_settings, save_settings
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)
router = APIRouter()

TELL_SECONDS = 5.0


@router.get("/spawn")
async def get_spawn_settings() -> dict[str, Any]:
    return asdict(load_settings())


@router.put("/spawn", dependencies=[Depends(verify_admin_token)])
async def put_spawn_settings(request: Request, body: dict[str, Any]) -> dict[str, Any]:
    """Store ``first`` and/or ``ratio``; null brings a default back."""
    values = {key: body[key] for key in ("first", "ratio") if key in body}
    try:
        saved = save_settings(values)
    except ConfigError as exc:
        raise HTTPException(400, str(exc)) from exc
    # An engine of this process has heard of it already.
    told = [
        asyncio.wait_for(ask_here(one, "node.spawn_settings_changed"), TELL_SECONDS)
        for one in live_services(request.app.state)
        if directory_of(one) is not None
    ]
    # A process that is not there reads the settings when it starts.
    for answer in await asyncio.gather(*told, return_exceptions=True):
        if isinstance(answer, Exception):
            logger.warning("a node did not hear of the spawn limits", error=str(answer))
    return asdict(saved)
