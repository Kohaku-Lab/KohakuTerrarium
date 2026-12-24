"""Expose redacted node-local Grok subscription status and billing usage."""

from fastapi import Depends

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.identity.node_routing import (
    call_node_identity,
    is_host_target,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.identity.grok.subscription import get_status, get_usage
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()

# How long the host waits on a worker for live billing.
NODE_USAGE_TIMEOUT_SECONDS = 90.0


@router.get("/grok-status")
async def grok_status(
    node: str = "",
    service: TerrariumService = Depends(get_service),
):
    """Return Grok subscription status from the node that will execute calls."""
    if is_host_target(node):
        return get_status()
    return await call_node_identity(service, node, "grok_status")


@router.get("/grok-usage")
async def grok_usage(
    node: str = "",
    service: TerrariumService = Depends(get_service),
):
    """Return live Grok CLI billing from the node that owns the credentials."""
    if is_host_target(node):
        return await get_usage()
    return await call_node_identity(
        service, node, "grok_usage", timeout=NODE_USAGE_TIMEOUT_SECONDS
    )


__all__ = ["router"]
