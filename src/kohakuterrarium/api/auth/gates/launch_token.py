"""Gate a desktop-owned server behind a per-launch token and a session cookie.

The desktop shell starts the server with ``KT_DESKTOP_LAUNCH_TOKEN`` set and opens
``/?kt_launch=<token>``. The first request that presents the token is redirected to
the same URL without it and receives an ``HttpOnly; SameSite=Strict`` cookie; every
other HTTP request and WebSocket handshake must carry that cookie, except those of
``kt-link``, which bring an invitation or a key of their own, and those of a program
that joined with a signature (``program_pass.py``). Requests whose ``Host`` or
``Origin`` is not loopback are refused, which closes DNS-rebinding and cross-site
access to the loopback port. A request that the entrance for paired devices
let in passes: it was checked there. With no token configured the middleware is not
installed.

A server that goes on without its window is shut: no token and no cookie opens it, and
only programs that joined go on. The next window gets a token of its own, which works
once like the first. A program that joined may ask for a page in the browser
(``PAGE_PATH``); such a page has a cookie of its own, which stays valid with the server.
"""

import json
import os
import secrets
from http.cookies import SimpleCookie
from urllib.parse import parse_qsl, urlencode, urlsplit

from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.api.auth.gates.entrance_mark import device_of
from kohakuterrarium.api.auth.gates.link_paths import LINK_PATHS
from kohakuterrarium.api.auth.gates.program_pass import JOIN_PATH, ProgramPasses
from kohakuterrarium.hosting.desktop_launch import (
    COOKIE_NAME,
    LAUNCH_ENV,
    PAGE_PATH,
    QUERY_PARAM,
    new_launch_token,
)

_LOOPBACK_NAMES = frozenset({"127.0.0.1", "localhost", "[::1]", "::1"})
_UNGATED_PATHS = frozenset({"/healthz", "/readyz", *LINK_PATHS})


class LaunchGate:
    """Hold the one-time launch token and the session secret it is exchanged for."""

    def __init__(self, token: str):
        self._token: str | None = token
        self._session = secrets.token_urlsafe(32)
        # The cookie of pages in the browser, and the tokens that still give it.
        self._browser = secrets.token_urlsafe(32)
        self._pages: set[str] = set()

    @classmethod
    def from_env(cls) -> "LaunchGate | None":
        """Read and remove the launch token from the environment."""
        token = os.environ.pop(LAUNCH_ENV, "").strip()
        return cls(token) if token else None

    def exchange(self, supplied: str) -> str | None:
        """Return the session secret for a correct, unused launch token."""
        if supplied in self._pages:
            self._pages.discard(supplied)
            return self._browser
        token = self._token
        if token is None or not secrets.compare_digest(
            supplied.encode("utf-8"), token.encode("utf-8")
        ):
            return None
        self._token = None
        return self._session

    def page_token(self) -> str:
        """A token for one page in the browser of this user."""
        self._pages.add(token := new_launch_token())
        return token

    def shut(self) -> None:
        """Let no window in any more, with whatever it was given before."""
        self._token = None
        self._session = secrets.token_urlsafe(32)

    def new_token(self) -> str:
        """A token for the next window; what windows got before is void."""
        self.shut()
        self._token = token = new_launch_token()
        return token

    def accepts_cookie(self, value: str) -> bool:
        return any(
            secrets.compare_digest(value.encode("utf-8"), good.encode("utf-8"))
            for good in (self._session, self._browser)
        )


def _header(scope: Scope, name: bytes) -> str:
    for key, value in scope.get("headers", []) or []:
        if key.lower() == name:
            return value.decode("latin-1")
    return ""


def _hostname(netloc: str) -> str:
    if netloc.startswith("["):
        return netloc.split("]", 1)[0] + "]"
    return netloc.rsplit(":", 1)[0] if ":" in netloc else netloc


def _cookie(scope: Scope) -> str:
    jar: SimpleCookie = SimpleCookie()
    try:
        jar.load(_header(scope, b"cookie"))
    except ValueError:
        return ""
    morsel = jar.get(COOKIE_NAME)
    return morsel.value if morsel else ""


async def _send_json(send: Send, answer: dict[str, str]) -> None:
    body = json.dumps(answer).encode("ascii")
    headers = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(body)).encode("ascii")),
        (b"cache-control", b"no-store"),
    ]
    await send({"type": "http.response.start", "status": 200, "headers": headers})
    await send({"type": "http.response.body", "body": body})


class LaunchTokenMiddleware:
    """Enforce :class:`LaunchGate` on HTTP requests and WebSocket handshakes.

    ``programs`` lets other programs of this user in; without it none can join.
    """

    def __init__(
        self, app: ASGIApp, gate: LaunchGate, programs: ProgramPasses | None = None
    ):
        self._app = app
        self._gate = gate
        self._programs = programs

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self._app(scope, receive, send)
            return
        if device_of(scope) is not None:
            await self._app(scope, receive, send)
            return
        if not self._origin_allowed(scope):
            await self._refuse(scope, send, 403, "foreign origin")
            return
        if scope["type"] == "http" and scope.get("path") in _UNGATED_PATHS:
            await self._app(scope, receive, send)
            return
        if self._gate.accepts_cookie(_cookie(scope)):
            await self._app(scope, receive, send)
            return
        if self._programs is not None:
            if self._programs.accepts(scope):
                if scope["type"] == "http" and scope.get("path") == PAGE_PATH:
                    await _send_json(send, {"token": self._gate.page_token()})
                    return
                await self._app(scope, receive, send)
                return
            if scope["type"] == "http" and scope.get("path") == JOIN_PATH:
                await self._join(scope, send)
                return
        if scope["type"] == "http" and scope.get("method") == "GET":
            session = self._exchange(scope)
            if session is not None:
                await self._redirect(scope, send, session)
                return
        await self._refuse(scope, send, 401, "launch token required")

    def _origin_allowed(self, scope: Scope) -> bool:
        host = _header(scope, b"host")
        if _hostname(host) not in _LOOPBACK_NAMES:
            return False
        origin = _header(scope, b"origin")
        return not origin or urlsplit(origin).netloc == host

    def _exchange(self, scope: Scope) -> str | None:
        query = scope.get("query_string", b"").decode("latin-1")
        for key, value in parse_qsl(query):
            if key == QUERY_PARAM:
                return self._gate.exchange(value)
        return None

    async def _redirect(self, scope: Scope, send: Send, session: str) -> None:
        query = [
            (key, value)
            for key, value in parse_qsl(
                scope.get("query_string", b"").decode("latin-1")
            )
            if key != QUERY_PARAM
        ]
        location = scope.get("path", "/") + (f"?{urlencode(query)}" if query else "")
        await send(
            {
                "type": "http.response.start",
                "status": 302,
                "headers": [
                    (b"location", location.encode("latin-1")),
                    (
                        b"set-cookie",
                        f"{COOKIE_NAME}={session}; Path=/; HttpOnly; SameSite=Strict".encode(
                            "latin-1"
                        ),
                    ),
                    (b"content-length", b"0"),
                    (b"cache-control", b"no-store"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": b""})

    async def _join(self, scope: Scope, send: Send) -> None:
        given = self._programs.join(scope) if scope["method"] == "POST" else None
        if given is None:
            await self._refuse(scope, send, 401, "not signed for this server")
            return
        await _send_json(send, {"pass": given})

    async def _refuse(self, scope: Scope, send: Send, status: int, reason: str) -> None:
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 4401, "reason": reason})
            return
        body = reason.encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"text/plain; charset=utf-8"),
                    (b"content-length", str(len(body)).encode("ascii")),
                    *([(b"x-auth-required", b"launch")] if status == 401 else []),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


__all__ = [
    "COOKIE_NAME",
    "LAUNCH_ENV",
    "LaunchGate",
    "LaunchTokenMiddleware",
    "QUERY_PARAM",
]
