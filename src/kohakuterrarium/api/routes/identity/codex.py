"""Expose node-targeted Codex OAuth, usage, and reset-credit operations.

Worker requests execute on the selected worker because Codex OAuth credentials
are process-local and cannot be reused from the host.
"""

import asyncio
import json
from typing import Literal

from fastapi import Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.identity.node_routing import (
    call_node_identity,
    is_host_target,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import KTError
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred, deferred_module

in_all_languages = deferred("kohakuterrarium.core.config.words:in_all_languages")

consume_reset_credit_async = deferred(
    "kohakuterrarium.studio.identity.codex.oauth:consume_reset_credit_async"
)
get_status = deferred("kohakuterrarium.studio.identity.codex.oauth:get_status")
get_usage_async = deferred(
    "kohakuterrarium.studio.identity.codex.oauth:get_usage_async"
)
login_async = deferred("kohakuterrarium.studio.identity.codex.oauth:login_async")

httpx = deferred_module("httpx")

router = Router()

# Device-code polling can leave the NDJSON stream idle long enough for mobile
# clients or NATs to drop it. Periodic frames keep the transport alive; the
# module-level value also permits shorter test intervals.
HEARTBEAT_INTERVAL = 15.0

# How long the host waits for a worker to get a code.
NODE_CODE_TIMEOUT_SECONDS = 60.0

# How long the host waits on a worker for an interactive login.
NODE_LOGIN_TIMEOUT_SECONDS = 930.0


def _said(error: Exception) -> str:
    """What went wrong, without the type where the message is written for people."""
    if isinstance(error, HTTPException):
        return str(error.detail)
    if isinstance(error, (KTError, TimeoutError)) and str(error):
        return str(error)
    return f"{type(error).__name__}: {error}"


@router.post("/codex-login", dependencies=[Depends(verify_admin_token)])
async def codex_login(
    node: str = "",
    service: TerrariumService = Depends(get_service),
):
    """Run the Codex OAuth flow on the targeted node."""
    if is_host_target(node):
        try:
            return await login_async()
        except Exception as e:
            raise HTTPException(500, f"Codex login failed: {e}") from e
    # Worker login waits for interactive OAuth completion, so it requires a
    # longer cross-node request timeout than ordinary identity operations.
    return await call_node_identity(
        service, node, "codex_login", timeout=NODE_LOGIN_TIMEOUT_SECONDS
    )


@router.post(
    "/codex-login-stream",
    dependencies=[Depends(verify_admin_token)],
)
async def codex_login_stream(
    node: str = "",
    way: Literal["browser", "code"] = "code",
    service: TerrariumService = Depends(get_service),
):
    """Run a Codex sign-in as a line-delimited JSON event stream.

    ``way=browser`` is for a page on the computer that runs KT, because the
    sign-in page comes back to a local port; a worker always uses the code. The
    stream emits ``browser_url`` or ``device_code``, periodic pings, and one
    terminal ``completed`` or ``error``.
    """
    queue: asyncio.Queue = asyncio.Queue()

    async def emit_browser_url(url: str):
        await queue.put({"event": "browser_url", "url": url})

    async def emit_device_code(verification_url: str, user_code: str, expires_in: int):
        """Queue device-code details before polling begins."""
        await queue.put(
            {
                "event": "device_code",
                "verification_url": verification_url,
                "user_code": user_code,
                "expires_in": expires_in,
            }
        )

    async def run_login():
        """Produce login events and terminate the queue with a sentinel."""
        try:
            if is_host_target(node):
                result = await login_async(
                    way=way,
                    on_browser_url=emit_browser_url,
                    on_device_code=emit_device_code,
                    open_browser=False,
                )
            else:
                shown = await call_node_identity(
                    service, node, "codex_login_code", timeout=NODE_CODE_TIMEOUT_SECONDS
                )
                await emit_device_code(shown["url"], shown["code"], shown["seconds"])
                result = await call_node_identity(
                    service,
                    node,
                    "codex_login_wait",
                    timeout=NODE_LOGIN_TIMEOUT_SECONDS,
                )
            await queue.put(
                {
                    "event": "completed",
                    "expires_at": result.get("expires_at"),
                }
            )
        except Exception as exc:
            message = _said(exc)
            said = in_all_languages(message)
            await queue.put({"event": "error", "message": message, "said": said})
        finally:
            # A sentinel closes the consumer after every terminal outcome.
            await queue.put(None)

    async def stream():
        """Yield queued events and cancel login if the client disconnects."""
        task = asyncio.create_task(run_login())
        try:
            while True:
                try:
                    event = await asyncio.wait_for(
                        queue.get(), timeout=HEARTBEAT_INTERVAL
                    )
                except asyncio.TimeoutError:
                    # Ping events carry no state; they only prevent idle
                    # transport timeouts during device-code polling.
                    yield json.dumps({"event": "ping"}) + "\n"
                    continue
                if event is None:
                    break
                yield json.dumps(event) + "\n"
        finally:
            if not task.done():
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@router.get("/codex-status")
async def codex_status(
    node: str = "",
    service: TerrariumService = Depends(get_service),
):
    """Return Codex authentication status from the targeted node."""
    if is_host_target(node):
        return get_status()
    return await call_node_identity(service, node, "codex_status")


@router.get("/codex-usage")
async def get_codex_usage(
    node: str = "",
    service: TerrariumService = Depends(get_service),
):
    """Return live Codex rate limits and reset credits for the target node.

    Host requests fetch usage directly; worker requests execute against that
    worker's own credentials.
    """
    if is_host_target(node):
        try:
            return await get_usage_async()
        except Exception as e:
            raise HTTPException(401, f"Failed to refresh Codex tokens: {e}") from e
    return await call_node_identity(service, node, "codex_usage")


class CodexResetConsumeRequest(BaseModel):
    """Identify an optional idempotent Codex reset-credit redemption.

    Without ``credit_id`` any credit is spent; an empty one names none.
    """

    idempotency_key: str | None = None
    credit_id: str | None = Field(default=None, min_length=1)


@router.post("/codex-reset-consume", dependencies=[Depends(verify_admin_token)])
async def codex_reset_consume(
    req: CodexResetConsumeRequest,
    node: str = "",
    service: TerrariumService = Depends(get_service),
):
    """Redeem a Codex reset credit on the targeted node.

    The response does not mutate cached usage optimistically; callers must
    refetch authoritative usage after reset or already-redeemed outcomes.
    """
    if is_host_target(node):
        try:
            return await consume_reset_credit_async(
                idempotency_key=req.idempotency_key or None,
                credit_id=req.credit_id,
            )
        except PermissionError as e:
            raise HTTPException(401, str(e)) from e
        except httpx.HTTPStatusError as e:
            # Preserve upstream authentication failures as 401; other upstream
            # failures represent gateway or transport errors.
            if e.response.status_code == 401:
                raise HTTPException(401, f"Codex rejected the request: {e}") from e
            raise HTTPException(502, f"Codex reset consume failed: {e}") from e
        except Exception as e:
            raise HTTPException(502, f"Codex reset consume failed: {e}") from e
    return await call_node_identity(
        service,
        node,
        "codex_reset_consume",
        {
            "idempotency_key": req.idempotency_key or "",
            "credit_id": req.credit_id or "",
        },
    )
