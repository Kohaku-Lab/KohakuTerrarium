"""How long log files are kept: ``GET`` / ``PUT /api/settings/logs``."""

from dataclasses import asdict
from typing import Any

from fastapi import Depends, HTTPException

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.utils.log_files import load_settings, save_settings

router = Router()


@router.get("/logs")
async def get_log_settings() -> dict[str, Any]:
    """After how many days KT deletes a log file; 0 is never."""
    return asdict(load_settings())


@router.put("/logs", dependencies=[Depends(verify_admin_token)])
async def put_log_settings(body: dict[str, Any]) -> dict[str, Any]:
    """Store ``keep_days``; null brings the default back."""
    values = {key: body[key] for key in ("keep_days",) if key in body}
    try:
        return asdict(save_settings(values))
    except ConfigError as exc:
        raise HTTPException(400, str(exc)) from exc
