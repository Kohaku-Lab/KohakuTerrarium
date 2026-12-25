"""``/api/extensions/ui``: list package UI, toggle it, and mint asset tokens."""

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.gates.asset_token import mint_asset_token
from kohakuterrarium.api.ext import require_admin, require_user
from kohakuterrarium.api.ext.policy import (
    desktop_pet,
    dev_overrides,
    slot_enabled,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.packages.slots.ui import get_package_ui, list_package_ui
from kohakuterrarium.studio.identity import ui_extensions
from kohakuterrarium.utils.deferred import deferred

tried_with = deferred("kohakuterrarium.packages.marketplace.marketplace:tried_with")

router = Router()


class EnableRequest(BaseModel):
    enabled: bool | None = None


class AssetTokenRequest(BaseModel):
    package: str = Field(min_length=1)


def _listing() -> dict:
    dev = dev_overrides()
    choices = ui_extensions.load_choices()
    packages = []
    for slot in list_package_ui():
        record = slot.to_dict()
        record["enabled"] = slot_enabled(slot)
        record["fits"] = tried_with(slot.framework)
        record["choice"] = choices.get(slot.package)
        record["dev_url"] = dev.get(slot.package, "")
        record["desktop_pet"] = slot.package not in dev and desktop_pet(slot)
        packages.append(record)
    return {"packages": packages}


@router.get("")
async def list_ui_extensions(_user=Depends(require_user)) -> dict:
    """Every installed package's UI contributions and whether each is live.

    ``fits`` is false for a package whose author does not name the running version of
    KohakuTerrarium; its pages work and say so.
    """
    return await run_in_io_executor(_listing)


@router.put("/{package}")
async def set_ui_extension_enabled(
    package: str,
    req: EnableRequest,
    _admin: None = Depends(require_admin),
) -> dict:
    """Enable or disable a package's UI; ``enabled: null`` restores the default."""
    if get_package_ui(package) is None:
        raise HTTPException(
            status_code=404,
            detail={"error": "not_found", "message": f"no UI in package {package}"},
        )
    await run_in_io_executor(ui_extensions.set_enabled, package, req.enabled)
    return await run_in_io_executor(_listing)


@router.post("/asset-token")
async def create_asset_token(
    req: AssetTokenRequest, request: Request, _user=Depends(require_user)
) -> dict:
    """A short-lived token for one package's ``/api/ext/<pkg>/ui/<token>/<file>`` URLs."""
    secret = getattr(request.app.state, "ui_asset_secret", None)
    if not isinstance(secret, bytes):
        raise HTTPException(
            status_code=503,
            detail={"error": "unavailable", "message": "asset tokens not configured"},
        )
    slot = get_package_ui(req.package)
    if slot is None or not slot_enabled(slot):
        raise HTTPException(
            status_code=404,
            detail={"error": "not_found", "message": f"no enabled UI in {req.package}"},
        )
    token, expires_at = mint_asset_token(secret, slot.package)
    return {"token": token, "expires_at": expires_at, "package": slot.package}
