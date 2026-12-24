"""Spawn limits of the whole KT: ``GET`` / ``PUT /api/settings/spawn``."""

from dataclasses import asdict
from typing import Any

from fastapi import Depends, HTTPException, Request

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.deps import awake_services
from kohakuterrarium.api.routes.identity.telling import tell_nodes
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.studio.node.sessions.here import directory_of
from kohakuterrarium.terrarium.spawn.settings import load_settings, save_settings

router = Router()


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
    apart = [
        one
        for one in awake_services(request.app.state)
        if directory_of(one) is not None
    ]
    await tell_nodes(apart, "node.spawn_settings_changed")
    return asdict(saved)
