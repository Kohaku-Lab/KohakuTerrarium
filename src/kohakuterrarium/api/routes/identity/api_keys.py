"""Manage node-local provider API keys and refresh live host credentials.

A worker target reads or mutates that worker's own key file, keeping credentials
independent across nodes. Host mutations notify every live local provider so
rotated or fallback credentials can take effect without restarting creatures.
"""

from typing import Any

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.deps import awake_services, get_service
from kohakuterrarium.api.routes.identity.node_routing import (
    call_node_identity,
    is_host_target,
)
from kohakuterrarium.api.routes.identity.telling import tell_nodes
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import error_text
from kohakuterrarium.studio.identity.api_keys import (
    keys_place,
    list_keys_payload,
    remove_key,
    set_key,
)
from kohakuterrarium.studio.persistence.live import files_node
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


async def _reload_provider_credentials(
    request: Request, service: TerrariumService
) -> int:
    """Let the models on this computer read their keys again; how many changed.

    A change of a worker's own keys is handled on that worker.
    """
    here = {id(one): one for one in (service, *awake_services(request.app.state))}
    running = [one for one in here.values() if files_node(one) is not None]
    return sum(await tell_nodes(running, "creatures.reload_credentials"))


class ApiKeyRequest(BaseModel):
    """Carry a provider name and replacement API key."""

    provider: str
    key: str


@router.get("/keys")
async def get_keys(
    node: str = "",
    service: TerrariumService = Depends(get_service),
    paths: HostPaths = Depends(get_host_paths),
):
    """List configured provider keys on the targeted node without exposing secrets.

    ``stored_in`` is their file, empty for the keychain of the system; it is missing
    when an older worker does not say it.
    """
    if is_host_target(node):
        resp = {"providers": list_keys_payload(), "stored_in": keys_place()}
    else:
        resp = await call_node_identity(service, node, "list_keys")
    answer: dict[str, Any] = {"providers": resp.get("providers") or []}
    if "stored_in" in resp:
        answer["stored_in"] = paths.shown(resp["stored_in"])
    return answer


@router.post("/keys", dependencies=[Depends(verify_admin_token)])
async def set_key_route(
    request: Request,
    req: ApiKeyRequest,
    node: str = "",
    service: TerrariumService = Depends(get_service),
):
    """Persist a provider key on the target and refresh affected live providers."""
    if is_host_target(node):
        try:
            set_key(req.provider, req.key)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        except LookupError as e:
            raise HTTPException(404, error_text(e)) from e
        rotated = await _reload_provider_credentials(request, service)
        return {"status": "saved", "provider": req.provider, "rotated": rotated}
    return await call_node_identity(
        service,
        node,
        "save_key",
        {"provider": req.provider, "key": req.key},
    )


@router.delete("/keys/{provider}", dependencies=[Depends(verify_admin_token)])
async def remove_key_route(
    request: Request,
    provider: str,
    node: str = "",
    service: TerrariumService = Depends(get_service),
):
    """Remove a provider key on the target and refresh credential fallbacks."""
    if is_host_target(node):
        try:
            remove_key(provider)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        except LookupError as e:
            raise HTTPException(404, error_text(e)) from e
        # Providers may retain a cached value when no replacement exists, while
        # providers with an environment fallback can rotate immediately.
        rotated = await _reload_provider_credentials(request, service)
        return {"status": "removed", "provider": provider, "rotated": rotated}
    return await call_node_identity(
        service,
        node,
        "remove_key",
        {"provider": provider},
    )
