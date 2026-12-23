"""The gate of the entrance: checks every request, then hands it to KT.

It looks at one thing only: whether the request brings the secret of a paired device.
Where the connection comes from never counts, because a tunnel program runs on this
computer and makes everybody look local. A caller without a device gets the pairing
page or a refusal, always with status 401, and the app is not called.
"""

import asyncio
import hashlib
import hmac
import json
import secrets
from collections.abc import Awaitable, Callable
from typing import Any

from starlette.datastructures import Headers
from starlette.requests import ClientDisconnect, Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.entrance_mark import ENTRANCE_SCOPE_KEY, PairedDevice
from kohakuterrarium.api.remote_access.entrance.address import Address
from kohakuterrarium.api.remote_access.entrance.connections import Connections
from kohakuterrarium.api.remote_access.pairing.agent import device_name
from kohakuterrarium.api.remote_access.pairing.desk import PairingDesk
from kohakuterrarium.api.remote_access.pairing.devices import Device, DeviceStore
from kohakuterrarium.api.remote_access.pairing.page import PAGE, PAGE_HEADERS
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# A checker sends a random value; the gate's refusal carries its keyed hash.
CHECK_HEADER = "x-kt-check"
PROOF_HEADER = "x-kt-entrance"
_MAX_CHECK_CHARS = 64

COOKIE_SECONDS = 400 * 24 * 3600
_MAX_PAIR_BYTES = 2048
_PAIR_BODY_SECONDS = 10
# Headers of the way here; KT must not read them as facts about the caller.
_DROPPED_PREFIXES = (b"x-forwarded-", b"cf-", b"tailscale-")
_DROPPED_HEADERS = frozenset(
    {b"cookie", b"forwarded", b"x-real-ip", b"cdn-loop", b"true-client-ip"}
)
_COMMON_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
}


class EntranceGate:
    """ASGI app in front of KT's app, for one way and one address at a time."""

    def __init__(
        self,
        app: ASGIApp,
        desk: PairingDesk,
        devices: DeviceStore,
        connections: Connections,
    ) -> None:
        self._app = app
        self._desk = desk
        self._devices = devices
        self._connections = connections
        self._proof_key = secrets.token_bytes(32)
        # Unset until the way is known: then nobody is let in.
        self.address: Address | None = None
        self.pairing_open = False

    def proof(self, check: str) -> str:
        """What only this gate can answer to a checker's random value."""
        return hmac.new(self._proof_key, check.encode(), hashlib.sha256).hexdigest()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            return
        headers = Headers(scope=scope)
        device = self._device_of(headers) if self._is_for_here(headers) else None
        if device is None:
            await self._answer_stranger(scope, receive, send, headers)
            return
        refusal = self._refusal_for_device(scope, headers)
        if refusal is not None:
            await refusal(scope, receive, send)
            return
        if self._devices.needs_touch(device):
            self._note_use(device)
            send = self._with_new_cookie(send, device, headers)
        await self._connections.run(
            device.id, self._app, self._scope_for_app(scope, device), receive, send
        )

    def _is_for_here(self, headers: Headers) -> bool:
        """Whether the request names this entrance's own address."""
        hosts = headers.getlist("host")
        return (
            self.address is not None
            and len(hosts) == 1
            and self.address.is_host(hosts[0])
        )

    def _is_own_page(self, headers: Headers) -> bool:
        """Whether no page of another address sent the request."""
        return all(o == self.address.origin for o in headers.getlist("origin"))

    def _device_of(self, headers: Headers) -> Device | None:
        for cookie in _device_cookies(headers, self.address.cookie_name):
            device = self._devices.find(cookie, self.address.place)
            if device is not None:
                return device
        return None

    # ── callers without a device ──────────────────────────────────────

    async def _answer_stranger(
        self, scope: Scope, receive: Receive, send: Send, headers: Headers
    ) -> None:
        steps: dict[str, Callable[[dict, Headers], Awaitable[Response]]] = {
            "/pair/start": self._start_pairing,
            "/pair/wait": self._wait_for_answer,
        }
        step = steps.get(scope["path"])
        if (
            step is not None
            and scope["type"] == "http"
            and scope["method"] == "POST"
            and self.pairing_open
            and self._is_for_here(headers)
            and self._is_own_page(headers)
        ):
            body = await _read_small_json(Request(scope, receive))
            answer = await step(body, headers)
            answer.headers.update(_COMMON_HEADERS)
        else:
            answer = self._refuse_stranger(scope, headers)
        await answer(scope, receive, send)

    def _refuse_stranger(self, scope: Scope, headers: Headers) -> Response:
        wants_page = (
            scope["type"] == "http"
            and scope["method"] == "GET"
            and "text/html" in headers.get("accept", "")
            and self._is_for_here(headers)
        )
        if wants_page:
            answer = Response(PAGE, 401, PAGE_HEADERS)
        else:
            error = {
                "error": "pairing_required",
                "message": "this device is not paired",
            }
            answer = JSONResponse({"detail": error}, 401)
        answer.headers.update(_COMMON_HEADERS)
        check = headers.get(CHECK_HEADER, "")
        if check and len(check) <= _MAX_CHECK_CHARS and check.isascii():
            answer.headers[PROOF_HEADER] = self.proof(check)
        return answer

    async def _start_pairing(self, body: dict[str, Any], headers: Headers) -> Response:
        agent = device_name(headers.get("user-agent", ""))
        request = self._desk.claim(str(body.get("code", "")), agent)
        if request is None:
            logger.warning("A device tried a pairing code that is not valid")
            return JSONResponse({"error": "code_not_valid"}, 401)
        return JSONResponse({"ticket": request.ticket, "number": request.number})

    async def _wait_for_answer(
        self, body: dict[str, Any], headers: Headers
    ) -> Response:
        request = self._desk.look(str(body.get("ticket", "")))
        if request is None:
            return JSONResponse({"state": "gone"}, 401)
        answer = JSONResponse({"state": request.answer})
        if request.answer == "allowed":
            address = self.address
            device, cookie = await run_in_io_executor(
                self._devices.add, request.agent, address.place
            )
            logger.info("Device paired", device_name=device.name)
            self._set_cookie(answer, cookie)
        return answer

    def _set_cookie(self, answer: Response, cookie: str) -> None:
        answer.set_cookie(
            self.address.cookie_name,
            cookie,
            max_age=COOKIE_SECONDS,
            path="/",
            secure=self.address.secure,
            httponly=True,
            samesite="lax",
        )

    # ── paired devices ────────────────────────────────────────────────

    def _refusal_for_device(self, scope: Scope, headers: Headers) -> Response | None:
        if not self._is_own_page(headers):
            error = {"error": "foreign_page", "message": "sent by another address"}
            return JSONResponse({"detail": error}, 403)
        return None

    def _note_use(self, device: Device) -> None:
        task = asyncio.ensure_future(run_in_io_executor(self._devices.touch, device.id))
        task.add_done_callback(_log_failure)

    def _with_new_cookie(self, send: Send, device: Device, headers: Headers) -> Send:
        """Start the browser's time for the cookie again: a used device stays paired."""
        sent = _device_cookies(headers, self.address.cookie_name)
        cookie = next((c for c in sent if c.startswith(f"{device.id}.")), "")
        fresh = Response()
        self._set_cookie(fresh, cookie)
        added = [pair for pair in fresh.raw_headers if pair[0] == b"set-cookie"]

        async def send_with_cookie(message: Message) -> None:
            if message["type"] == "http.response.start" and cookie:
                message = {**message, "headers": [*message["headers"], *added]}
            await send(message)

        return send_with_cookie

    def _scope_for_app(self, scope: Scope, device: Device) -> Scope:
        """The request as KT sees it: from a paired device, never from this computer."""
        kept = [
            (name, value)
            for name, value in scope["headers"]
            if name.lower() not in _DROPPED_HEADERS
            and not name.lower().startswith(_DROPPED_PREFIXES)
        ]
        cookies = _without_device(scope["headers"])
        if cookies:
            kept.append((b"cookie", cookies))
        kinds = {"http": ("http", "https"), "websocket": ("ws", "wss")}
        return {
            **scope,
            "headers": kept,
            "client": ("paired-device", 0),
            "scheme": kinds[scope["type"]][self.address.secure],
            ENTRANCE_SCOPE_KEY: PairedDevice(device.id, device.name),
        }


def _cookie_parts(headers: Headers) -> list[tuple[str, str]]:
    pairs = [p.strip() for v in headers.getlist("cookie") for p in v.split(";")]
    return [(p.partition("=")[0], p.partition("=")[2]) for p in pairs if p]


def _device_cookies(headers: Headers, name: str) -> list[str]:
    """The values sent under the device cookie's name; another service may add its own."""
    return [value for key, value in _cookie_parts(headers) if key == name][:4]


def _without_device(raw: list[tuple[bytes, bytes]]) -> bytes:
    """The other cookies: no part of KT ever sees a device's secret."""
    kept = [
        f"{key}={value}"
        for key, value in _cookie_parts(Headers(raw=raw))
        if not key.endswith("kt_device")
    ]
    return "; ".join(kept).encode("latin-1")


async def _read_small_json(request: Request) -> dict[str, Any]:
    """The JSON object of a short body; empty for anything else."""
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        return {}
    try:
        body = await asyncio.wait_for(_read_at_most(request), _PAIR_BODY_SECONDS)
        data = json.loads(body)
    except (asyncio.TimeoutError, ClientDisconnect, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


async def _read_at_most(request: Request) -> bytes:
    """The body, or nothing when it is longer than a pairing request can be."""
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > _MAX_PAIR_BYTES:
            return b""
    return body


def _log_failure(task: asyncio.Future) -> None:
    if not task.cancelled() and task.exception() is not None:
        logger.warning("Time of last use not stored", error=str(task.exception()))


__all__ = ["CHECK_HEADER", "EntranceGate", "PROOF_HEADER"]
