"""The gate of the entrance: checks every request, then hands it to KT.

It looks at one thing only: whether the request brings the secret of a paired device. An
agent outside KT brings an invitation or a key instead, which KT checks itself.
Where the connection comes from never counts, because a tunnel program runs on this
computer and makes everybody look local. A caller without a device gets the pairing
page or a refusal, always with status 401, and the app is not called.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from starlette.datastructures import Headers
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.gates.entrance_mark import (
    ENTRANCE_SCOPE_KEY,
    PairedDevice,
)
from kohakuterrarium.api.auth.gates.link_paths import LINK_PATHS
from kohakuterrarium.api.auth.gates.page_folder import asked_beside
from kohakuterrarium.api.remote_access.entrance.address import Address
from kohakuterrarium.api.remote_access.entrance.connections import Connections
from kohakuterrarium.api.places.door import DOOR
from kohakuterrarium.api.remote_access.pairing.agent import device_name
from kohakuterrarium.api.remote_access.pairing.desk import PairingRequest
from kohakuterrarium.api.remote_access.pairing.desks import PairingDesks
from kohakuterrarium.api.remote_access.pairing.devices import (
    Device,
    DeviceStore,
    note_use,
)
from kohakuterrarium.api.remote_access.pairing.page import PAGE, PAGE_HEADERS
from kohakuterrarium.api.remote_access.pairing.body import read_small_json
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

COOKIE_SECONDS = 400 * 24 * 3600
# Headers of the way here; KT must not read them as facts about the caller.
_DROPPED_PREFIXES = (b"x-forwarded-", b"cf-", b"tailscale-")
_DROPPED_HEADERS = frozenset(
    {b"cookie", b"forwarded", b"x-real-ip", b"cdn-loop", b"true-client-ip"}
)
# The number of an app that asks for a proof, in characters.
_NUMBER_LENGTH = range(32, 129)
# What this path answers is the same for everybody, so any page may read it: the app of a
# phone tells by it that a KT is at an address.
_KNOWN_PATH = "/healthz"
_NOT_PAIRED = (
    "This address of a KohakuTerrarium lets in paired devices. Open it in a browser and enter "
    "the code from its computer: Settings > Phone and remote. An agent such as Claude Code "
    "comes in with an invitation and kt-link."
)
_FOREIGN_PAGE = (
    "A page of another address has sent this. Open KohakuTerrarium itself: {here}"
)
# An address that leads here a moment before KT knows it: a page asks again by itself.
_SOON = {"Retry-After": "1", "Refresh": "1", "Cache-Control": "no-store"}
# More than a browser collects, from several KTs and from pairings that are over.
_MOST_COOKIES = 32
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
        desks: PairingDesks,
        devices: DeviceStore,
        connections: Connections,
    ) -> None:
        self._app = app
        self._desks = desks
        self._devices = devices
        self._connections = connections
        # One answer at a time: a device that asks twice at once is still one.
        self._pairing = asyncio.Lock()
        # Unset until the way is known: then nobody is let in, and nobody is a stranger.
        self.address: Address | None = None
        # Unset while the address is open for agents only: a device is then a stranger.
        self.for_devices = True
        # Unset while it is open for machines of the laboratory only.
        self.for_hands = True
        # Set while the address closes: nobody gets in any more, paired or not.
        self.closing = False

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            return
        if self.closing:
            await Response(status_code=503)(scope, receive, send)
            return
        if self.address is None:
            await Response(status_code=503, headers=_SOON)(scope, receive, send)
            return
        headers = Headers(scope=scope)
        for_hands = self.for_hands and scope["path"].startswith(DOOR)
        if for_hands and self.is_for_here(headers):
            # A machine that lends its hands: the code in the path is what lets it in.
            await self._app(scope, receive, send)
            return
        known = self.for_devices and self.is_for_here(headers)
        device, cookie = self._device_of(headers) if known else (None, "")
        by_key = None
        if known and device is None:
            device = by_key = self._device_of_key(scope)
        if device is None and known and _is_of_kt_link(scope):
            await self._let_agent_in(scope, receive, send)
            return
        if device is None:
            await self._answer_stranger(scope, receive, send, headers)
            return
        refusal = self._refusal_for_device(scope, headers)
        if refusal is not None and by_key is None:
            await refusal(scope, receive, send)
            return
        if cookie:
            self._desks.came_in(device.id)
        place, is_due = self.address.place, self._devices.needs_touch(device)
        if is_due or device.has_replaced(place, cookie):
            note_use(self._devices, device, place, cookie)
        if cookie and (is_due or _asks_for_page(scope, headers)):
            send = self._with_new_cookie(send, cookie, headers)
        inner, at = self._scope_for_app(scope, device), self.address.origin
        await self._connections.run(device.id, self._app, inner, receive, send, at)

    def is_for_here(self, headers: Headers) -> bool:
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

    def _device_of(self, headers: Headers) -> tuple[Device | None, str]:
        """The device that asks, and the cookie value that proves it."""
        for cookie in _device_cookies(headers, self.address.cookie_name):
            device = self._devices.find(cookie, self.address.place)
            if device is not None:
                return device, cookie
        return None, ""

    def _device_of_key(self, scope: Scope) -> Device | None:
        """The device whose page asks for a file beside it, with the key it was given."""
        folder, _ = asked_beside(self._app, scope) or (None, "")
        if folder is None:
            return None
        return self._devices.known(folder.device, self.address.place)

    # ── callers without a device ──────────────────────────────────────

    async def _let_agent_in(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Hand KT what an agent outside sends, which ends with the address."""

        async def receive_while_open() -> Message:
            message = await receive()
            # The address may have closed while the body came.
            is_open = self.for_devices and not self.closing
            return message if is_open else {"type": "http.disconnect"}

        inner, at = self._scope_for_app(scope), self.address.origin
        await self._connections.run(
            None, self._app, inner, receive_while_open, send, at
        )

    async def _answer_stranger(
        self, scope: Scope, receive: Receive, send: Send, headers: Headers
    ) -> None:
        steps: dict[str, Callable[[dict, Headers], Awaitable[Response]]] = {
            "/pair/start": self._start_pairing,
            "/pair/wait": self._wait_for_answer,
            "/pair/elsewhere": self._bring_ticket,
            "/pair/proof": self._prove,
        }
        step = steps.get(scope["path"])
        if (
            step is not None
            and scope["type"] == "http"
            and scope["method"] == "POST"
            and self.for_devices
            and self.is_for_here(headers)
            and self._is_own_page(headers)
        ):
            body = await read_small_json(Request(scope, receive))
            # The address may have closed while the body came.
            if self.closing:
                answer = Response(status_code=503)
            elif not self.for_devices:
                answer = self._refuse_stranger(scope, headers)
            else:
                answer = await step(body, headers)
            answer.headers.update(_COMMON_HEADERS)
        else:
            answer = self._refuse_stranger(scope, headers)
        await answer(scope, receive, send)

    def _refuse_stranger(self, scope: Scope, headers: Headers) -> Response:
        wants_page = (
            _asks_for_page(scope, headers)
            and self.for_hands
            and self.is_for_here(headers)
        )
        if wants_page:
            answer = Response(PAGE, 401, PAGE_HEADERS)
        else:
            error = {
                "error": "pairing_required",
                "message": _NOT_PAIRED,
            }
            answer = JSONResponse({"detail": error}, 401)
        answer.headers.update(_COMMON_HEADERS)
        if scope["path"] == _KNOWN_PATH:
            answer.headers["Access-Control-Allow-Origin"] = "*"
        return answer

    async def _start_pairing(self, body: dict[str, Any], headers: Headers) -> Response:
        agent = device_name(headers.get("user-agent", ""))
        request = self._desks.claim(
            str(body.get("code", "")), agent, self.address.origin
        )
        if request is None:
            logger.warning("A device tried a pairing code that is not valid")
            return JSONResponse({"error": "code_not_valid"}, 401)
        return JSONResponse({"ticket": request.ticket, "number": request.number})

    async def _wait_for_answer(
        self, body: dict[str, Any], headers: Headers
    ) -> Response:
        request, owner = self._desks.look(
            str(body.get("ticket", "")), self.address.origin
        )
        if request is None:
            return JSONResponse({"state": "gone"}, 401)
        answer = JSONResponse({"state": request.answer})
        if request.answer == "allowed":
            async with self._pairing:
                cookie = await self._cookie_for(request, owner)
            if cookie is None:
                return JSONResponse({"state": "gone"}, 401)
            self._set_cookie(answer, cookie)
        return answer

    async def _cookie_for(self, request: PairingRequest, owner: str) -> str | None:
        """What an allowed device proves itself with; another one each time it asks. None
        when it was removed meanwhile."""
        place = self.address.place
        if request.device_id:
            again = (self._devices.take_along, request.device_id, place)
            return await run_in_io_executor(*again)
        device, cookie = await run_in_io_executor(
            self._devices.add, request.device, place, owner
        )
        request.device_id = device.id
        logger.info("Device paired", device_name=device.name)
        return cookie

    async def _bring_ticket(self, body: dict[str, Any], headers: Headers) -> Response:
        """Let a device in here that is paired at another address of this KT."""
        address = self.address
        device_id = self._desks.tickets.use(str(body.get("ticket", "")), address.origin)
        cookie = device_id and await run_in_io_executor(
            self._devices.take_along, device_id, address.place, address.temporary
        )
        if not cookie:
            return JSONResponse({"state": "gone"}, 401)
        answer = JSONResponse({"state": "allowed"})
        self._set_cookie(answer, cookie)
        return answer

    async def _prove(self, body: dict[str, Any], headers: Headers) -> Response:
        """Prove to an app that this is the computer, by its login here or its ticket."""
        address, device_id = self.address, str(body.get("device", ""))
        number = str(body.get("number", ""))
        keys: list[str] = []
        if len(number) in _NUMBER_LENGTH:
            keys = self._desks.tickets.keys(device_id, address.origin)
            if device := self._devices.known(device_id, address.place):
                keys += device.hashes_at(address.place)
        return JSONResponse({"proofs": [address.proof(key, number) for key in keys]})

    def _set_cookie(self, answer: Response, cookie: str, names: int = 0) -> None:
        """Give the device its cookie, under the last ``names`` of its names or all."""
        for name in self.address.cookie_names(cookie.partition(".")[0])[-names:]:
            answer.set_cookie(
                name,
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
            said = _FOREIGN_PAGE.format(here=self.address.origin)
            error = {"error": "foreign_page", "message": said}
            return JSONResponse({"detail": error}, 403)
        return None

    def _with_new_cookie(self, send: Send, cookie: str, headers: Headers) -> Send:
        """Start the browser's time for the cookie again: a used device stays paired."""
        address, device_id = self.address, cookie.partition(".")[0]
        # The name without an id may hold the cookie of another KT of this computer.
        shared = dict(_cookie_parts(headers)).get(address.cookie_name, cookie)
        is_ours = shared.partition(".")[0] == device_id
        fresh = Response()
        self._set_cookie(fresh, cookie, names=0 if is_ours else 1)
        added = [pair for pair in fresh.raw_headers if pair[0] == b"set-cookie"]

        async def send_with_cookie(message: Message) -> None:
            begins = message["type"] in ("http.response.start", "websocket.accept")
            # A later secret may have been used meanwhile; this one must not replace it.
            if begins and self._devices.find(cookie, address.place) is not None:
                message = {**message, "headers": [*message.get("headers", ()), *added]}
            await send(message)

        return send_with_cookie

    def _scope_for_app(self, scope: Scope, device: Device | None = None) -> Scope:
        """The request as KT sees it: from a paired device if it has one, never from this
        computer."""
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
        seen = {
            **scope,
            "headers": kept,
            "client": ("paired-device" if device else "outside", 0),
            "scheme": kinds[scope["type"]][self.address.secure],
        }
        if device is not None:
            seen[ENTRANCE_SCOPE_KEY] = PairedDevice(
                device.id, device.name, self.address.origin
            )
        return seen


def _asks_for_page(scope: Scope, headers: Headers) -> bool:
    return (
        scope["type"] == "http"
        and scope["method"] == "GET"
        and "text/html" in headers.get("accept", "")
    )


def _is_of_kt_link(scope: Scope) -> bool:
    return scope["type"] == "http" and scope["path"] in LINK_PATHS


def _cookie_parts(headers: Headers) -> list[tuple[str, str]]:
    pairs = [p.strip() for v in headers.getlist("cookie") for p in v.split(";")]
    return [(p.partition("=")[0], p.partition("=")[2]) for p in pairs if p]


def _device_cookies(headers: Headers, name: str) -> list[str]:
    """The values sent as device cookies, those with an id in their name first."""
    sent = [one for one in _cookie_parts(headers) if one[0].startswith(name)]
    sent.sort(key=lambda one: one[0] == name)
    return [value for _, value in sent[:_MOST_COOKIES]]


def _without_device(raw: list[tuple[bytes, bytes]]) -> bytes:
    """The other cookies: no part of KT ever sees a device's secret."""
    kept = [
        f"{key}={value}"
        for key, value in _cookie_parts(Headers(raw=raw))
        if "kt_device" not in key
    ]
    return "; ".join(kept).encode("latin-1")


__all__ = ["EntranceGate"]
