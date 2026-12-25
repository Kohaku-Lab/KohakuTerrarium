"""Where this machine keeps provider API keys: the key file or the system keychain."""

from typing import Any

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel

from kohakuterrarium.api.auth.dependencies import verify_admin_token
from kohakuterrarium.api.routes.app.local import is_source_development
from kohakuterrarium.api.routing import Router
from kohakuterrarium.llm.profiles import secret_store
from kohakuterrarium.llm.profiles.api_keys import switch_secret_store

router = Router()


class SecretStoreRequest(BaseModel):
    mode: str


def _status(request: Request) -> dict[str, Any]:
    if is_source_development(request):
        return {
            "mode": "file",
            "active": "file",
            "available": False,
            "backend": "",
            "locked_by": "",
        }
    return {
        "mode": secret_store.configured_mode(),
        "active": secret_store.active(),
        "available": secret_store.keychain_available(),
        "backend": secret_store.backend_name(),
        "locked_by": secret_store.locked_by(),
    }


@router.get("/secret-store")
async def get_secret_store(request: Request) -> dict[str, Any]:
    """Report the chosen key store and whether a system keychain can be used."""
    return _status(request)


@router.post("/secret-store", dependencies=[Depends(verify_admin_token)])
async def set_secret_store(
    request: Request, body: SecretStoreRequest
) -> dict[str, Any]:
    """Move every stored API key to the key file or the system keychain."""
    if is_source_development(request):
        raise HTTPException(
            409, "system keychain management is unavailable in source mode"
        )
    if variable := secret_store.locked_by():
        raise HTTPException(
            409, f"{variable} in the environment of KT decides where keys are kept"
        )
    try:
        moved = switch_secret_store(body.mode)
    except secret_store.SecretStoreError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {**_status(request), "moved": moved}
