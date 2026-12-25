"""Where creatures run: ``GET`` / ``PUT /api/settings/node``."""

from dataclasses import asdict
from typing import Any

from fastapi import Depends, HTTPException

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.studio.identity.node_settings import (
    can_separate,
    load_settings,
    process_from_environment,
    save_settings,
)

router = Router()

_FIELDS = ("process", "idle_minutes")


def _view() -> dict[str, Any]:
    return {
        **asdict(load_settings()),
        "can_separate": can_separate(),
        # What the environment says goes before the setting.
        "from_environment": process_from_environment(),
    }


@router.get("/node")
async def get_node_settings() -> dict[str, Any]:
    """Whether creatures run in a process of their own, and what decides it."""
    return _view()


@router.put("/node", dependencies=[Depends(verify_admin_token)])
async def put_node_settings(body: dict[str, Any]) -> dict[str, Any]:
    """Store the values given; null brings a default back. The next server start reads them."""
    try:
        save_settings({key: body[key] for key in _FIELDS if key in body})
    except ConfigError as exc:
        raise HTTPException(400, str(exc)) from exc
    return _view()
