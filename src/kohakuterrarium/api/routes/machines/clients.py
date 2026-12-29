"""Control the workers of an account, its blocked machines and worker tokens.

These routes are available only while workers may connect. A worker that is
disconnected stays off until the user of either computer wants it back. Blocking
evicts a connected worker and keeps out its machine until it is unblocked, whatever
the user there does. Rotating the token keeps out everybody who has the old one.
"""

import asyncio
from typing import Any

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.dependencies import (
    get_optional_user,
    holds_admin_token,
    require_operator,
)
from kohakuterrarium.api.auth.nodes.worker_tokens import WorkerTokens
from kohakuterrarium.api.deps import get_service_factory, has_accounts, node_of
from kohakuterrarium.api.machines.workers import has_workers
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import KTError, error_text
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.studio import at_login
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

router = Router()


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


def known_workers(
    request: Request,
    account: int | None = None,
    service_factory: Any = Depends(get_service_factory),
    user: User | None = Depends(get_optional_user),
) -> Any | None:
    """Dependency: like :func:`workers_service`, ``None`` while nobody can have workers."""
    try:
        return workers_service(request, account, service_factory, user)
    except HTTPException as exc:
        if exc.status_code != 404:
            raise
        return None


def workers_host(
    _: None = Depends(takes_workers), service: Any = Depends(workers_service)
) -> HostEngine:
    """Dependency: what those workers join."""
    return service.host


def host_of_workers(
    request: Request, service: Any = Depends(workers_service)
) -> HostEngine:
    """Dependency: like :func:`workers_host`, also while no other machine may join."""
    if not has_workers(request.app.state, service):
        raise HTTPException(404, "no machine was ever connected here")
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
) -> dict[str, Any]:
    """Disconnect a worker, which stays off until the user here or there wants it back.

    ``stays_off`` is False for one that is too old for that and connects again by itself.
    """
    if node_id not in host.alive_clients():
        raise HTTPException(404, f"Unknown / disconnected node: {node_id}")
    try:
        stays = await host.part_client(node_id)
    except Exception as e:  # pragma: no cover - defensive
        logger.exception("disconnect_client failed", node_id=node_id)
        raise HTTPException(500, f"disconnect failed: {e}") from e
    return {"status": "ok", "node_id": node_id, "stays_off": stays}


@router.post(
    "/clients/{node_id}/connect-again", dependencies=[Depends(require_operator)]
)
async def connect_client_again(
    node_id: str, host: HostEngine = Depends(workers_host)
) -> dict[str, str]:
    """Let a worker that was disconnected here join at its next try, within seconds
    when it runs."""
    if not host.take_back(node_id):
        raise HTTPException(404, f"Not disconnected here: {node_id}")
    return {"status": "ok", "node_id": node_id}


@router.delete("/clients/{node_id}", dependencies=[Depends(require_operator)])
async def take_off_the_list(
    node_id: str, host: HostEngine = Depends(host_of_workers)
) -> dict[str, str]:
    """Take a machine that is away off the list of machines, until it connects again.

    Its conversations stay, and what waits for it goes on waiting.
    """
    if node_id in host.alive_clients():
        raise HTTPException(409, f"Machine {node_id!r} is connected; disconnect it")
    host.unlisted.add(node_id)
    return {"status": "ok", "node_id": node_id}


@router.post("/clients/{node_id}/block", dependencies=[Depends(require_operator)])
async def block_client(
    node_id: str, body: BlockReason, host: HostEngine = Depends(workers_host)
) -> dict[str, Any]:
    """Keep out the machine of worker ``node_id``, under any name; evict it if connected.

    A machine that was never connected is known by the name until it tries to join.
    """
    try:
        await host.block_client(node_id)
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
    """Let the worker ``node_id`` and its machine join again."""
    host.unblock_client(node_id)
    return {
        "status": "ok",
        "node_id": node_id,
        "block_size": len(host.blocked_clients()),
    }


@router.get("/clients/blocklist")
async def list_blocked(host: HostEngine = Depends(workers_host)) -> dict[str, Any]:
    """Return the names of the blocked workers."""
    return {"blocked": sorted(host.blocked_clients())}


@router.get("/clients/at-login")
async def starts_at_login(
    _: HostEngine = Depends(workers_host), service: Any = Depends(workers_service)
) -> dict[str, Any]:
    """Whether each worker starts when its user logs in; for one that is away, the last answer."""
    return {"workers": await at_login.states(service)}


class AtLogin(BaseModel):
    """Whether a worker is to start when its user logs in."""

    on: bool


@router.put("/clients/{node_id}/at-login", dependencies=[Depends(require_operator)])
async def set_start_at_login(
    node_id: str,
    body: AtLogin,
    host: HostEngine = Depends(workers_host),
    service: Any = Depends(workers_service),
) -> dict[str, Any]:
    """Switch it on a connected worker, which runs on; returns what holds then."""
    if node_id not in host._clients:
        raise HTTPException(404, f"Unknown / disconnected node: {node_id}")
    try:
        return await at_login.switch(service, node_id, body.on)
    except (KTError, OSError) as exc:
        raise HTTPException(409, error_text(exc)) from exc


@router.post(
    "/pairing-tokens/rotate",
    response_model=RotateResult,
    dependencies=[Depends(require_operator)],
)
async def rotate_pairing_token(
    request: Request,
    account: int | None = None,
    service: Any = Depends(known_workers),
    user: User | None = Depends(get_optional_user),
) -> RotateResult:
    """Install a fresh token for new joins, for the caller or for ``account``, also
    while no address is open.

    A worker belongs to the account of its token. Connected workers stay; only
    subsequent handshakes must present the new token. A token this server made is
    kept for its next start, and by the workers that joined with one and start at login;
    one given by the operator applies again then. Paired machines never get to know it.
    """
    state = request.app.state
    owner = account if account is not None else getattr(user, "id", None)
    try:
        token = await asyncio.to_thread(WorkerTokens(state).renew, owner)
    except LookupError as exc:
        raise HTTPException(404, error_text(exc)) from exc
    # A given main token comes back when the server starts again.
    lasts = state.lab_token_made or token != state.lab_token
    if service is not None and lasts:
        paired = service.host.paired_clients().values()
        shown = service.host.alive_clients() - set(paired)
        service.host.knows_code.keep_only(shown)
        await at_login.renew_token(service, token, shown)
    return RotateResult(
        token=token,
        note=(
            "New joins use this token; existing connections are unaffected. "
            "Share via a secure channel — do not paste in chat / commit logs."
        ),
    )


__all__ = ["router", "workers_service"]
