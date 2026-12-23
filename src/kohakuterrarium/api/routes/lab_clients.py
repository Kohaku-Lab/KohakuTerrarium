"""Control the workers of an account, its transient blocklist and worker tokens.

These routes are available only while workers may connect. Blocking rejects future
handshakes and evicts an active client, but the blocklist is intentionally
process-local; rotating the token is the durable way to invalidate access after a
restart.
"""

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from kohakuterrarium.api.auth.dependencies import (
    get_optional_user,
    holds_admin_token,
    require_operator,
)
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.auth.worker_tokens import WorkerTokens
from kohakuterrarium.api.deps import get_service_factory, has_accounts, node_of
from kohakuterrarium.errors import error_text
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter()


def takes_workers(request: Request) -> None:
    """Dependency: 404 while no worker may connect."""
    if getattr(request.app.state, "lab_mode", "") != "lab-host":
        raise HTTPException(404, "lab routes are only available in lab-host mode")


def workers_service(
    request: Request,
    account: int | None = None,
    service_factory: Any = Depends(get_service_factory),
    user: User | None = Depends(get_optional_user),
) -> Any:
    """Dependency: the service with the workers a request is about.

    They are those of the caller. An operator may name another ``account``; the admin
    token without a login means the account of the main worker token.
    """
    state = request.app.state
    alone = user is None and holds_admin_token(request)
    if not has_accounts(state) or (account is None and not alone):
        return service_factory()
    require_operator(request, user)
    try:
        return node_of(state, WorkerTokens(state).owner(account)).service
    except LookupError as exc:
        raise HTTPException(404, error_text(exc)) from exc


def workers_host(
    _: None = Depends(takes_workers), service: Any = Depends(workers_service)
) -> HostEngine:
    """Dependency: what those workers join."""
    return service.host


class BlockReason(BaseModel):
    """Describe the operator-supplied reason for blocking a client."""

    reason: str | None = None


class RotateResult(BaseModel):
    """Return a newly installed pairing token and its activation semantics."""

    token: str
    note: str


@router.post("/clients/{node_id}/disconnect", dependencies=[Depends(require_operator)])
async def disconnect_client(
    node_id: str, host: HostEngine = Depends(workers_host)
) -> dict[str, Literal["ok"] | str]:
    """Evict a connected client without preventing a later reconnect."""
    client = host._clients.get(node_id)
    if client is None:
        raise HTTPException(404, f"Unknown / disconnected node: {node_id}")
    try:
        await host._disconnect_client(client, reason="operator-disconnect")
    except Exception as e:  # pragma: no cover - defensive
        logger.exception("disconnect_client failed", node_id=node_id)
        raise HTTPException(500, f"disconnect failed: {e}") from e
    return {"status": "ok", "node_id": node_id}


@router.post("/clients/{node_id}/block", dependencies=[Depends(require_operator)])
async def block_client(
    node_id: str, body: BlockReason, host: HostEngine = Depends(workers_host)
) -> dict[str, Any]:
    """Block future handshakes for ``node_id`` and evict it if connected.

    The block is process-local; rotating the pairing token is required to
    invalidate credentials across host restarts.
    """
    host.block_client_id(node_id)
    # A block must take effect immediately, not only on the next handshake.
    client = host._clients.get(node_id)
    if client is not None:
        try:
            await host._disconnect_client(client, reason="operator-block")
        except Exception as e:  # pragma: no cover - defensive
            logger.exception("block disconnect failed", node_id=node_id)
            raise HTTPException(500, f"block disconnect failed: {e}") from e
    return {
        "status": "ok",
        "node_id": node_id,
        "reason": body.reason or "",
        "block_size": len(host.blocked_clients()),
    }


@router.delete("/clients/blocklist/{node_id}", dependencies=[Depends(require_operator)])
async def unblock_client(
    node_id: str, host: HostEngine = Depends(workers_host)
) -> dict[str, Any]:
    """Remove ``node_id`` from the blocklist."""
    host.unblock_client_id(node_id)
    return {
        "status": "ok",
        "node_id": node_id,
        "block_size": len(host.blocked_clients()),
    }


@router.get("/clients/blocklist")
async def list_blocked(host: HostEngine = Depends(workers_host)) -> dict[str, Any]:
    """Return the blocked client IDs."""
    return {"blocked": sorted(host.blocked_clients())}


@router.post(
    "/pairing-tokens/rotate",
    response_model=RotateResult,
    dependencies=[Depends(require_operator), Depends(takes_workers)],
)
def rotate_pairing_token(
    request: Request,
    account: int | None = None,
    user: User | None = Depends(get_optional_user),
) -> RotateResult:
    """Install a fresh token for new joins, for the caller or for ``account``.

    A worker belongs to the account of its token. Connected workers stay; only
    subsequent handshakes must present the new token. A token this server made is
    kept for its next start; one given by the operator applies again then.
    """
    owner = account if account is not None else getattr(user, "id", None)
    try:
        token = WorkerTokens(request.app.state).renew(owner)
    except LookupError as exc:
        raise HTTPException(404, error_text(exc)) from exc
    return RotateResult(
        token=token,
        note=(
            "New joins use this token; existing connections are unaffected. "
            "Share via a secure channel — do not paste in chat / commit logs."
        ),
    )


__all__ = ["router", "workers_service"]
