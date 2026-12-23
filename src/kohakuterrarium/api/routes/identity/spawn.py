"""Spawn limits of the whole KT: ``GET`` / ``PUT /api/settings/spawn``."""

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.terrarium.spawn.settings import load_settings, save_settings

router = APIRouter()


@router.get("/spawn")
async def get_spawn_settings() -> dict[str, Any]:
    return asdict(load_settings())


@router.put("/spawn", dependencies=[Depends(verify_admin_token)])
async def put_spawn_settings(body: dict[str, Any]) -> dict[str, Any]:
    """Store ``first`` and/or ``ratio``; null brings a default back."""
    values = {key: body[key] for key in ("first", "ratio") if key in body}
    try:
        return asdict(save_settings(values))
    except ConfigError as exc:
        raise HTTPException(400, str(exc)) from exc
