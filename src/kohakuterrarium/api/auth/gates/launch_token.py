"""Gate a desktop-owned server behind a per-launch token and a session cookie.

The desktop shell starts the server with ``KT_DESKTOP_LAUNCH_TOKEN`` set and opens
``/?kt_launch=<token>``. The first request that presents the token is redirected to
the same URL without it and receives an ``HttpOnly; SameSite=Strict`` cookie; every
other HTTP request and WebSocket handshake must carry that cookie, except those of
``kt-link``, which bring an invitation or a key of their own, and those of a program
that joined with a signature (``program_pass.py``) and those for the UI files of a package,
whose address holds a token (``asset_token.py``). A request that the entrance for paired
devices let in passes: it was checked there. With no token configured the middleware is
not installed.

The cookie counts only for the page of this server: a browser also sends it for the page
of another program of this computer, whose port it does not tell apart.

A request without a cookie that came under another name or through a proxy of the user is
judged by ``let_in_names.py``: it passes under a name that the user let in, or when the
server has a login, which is then asked for.

A server that goes on without its window is shut: no token and no cookie opens it, and
only programs that joined go on. The next window gets a token of its own, which works
once like the first. A program that joined may ask for a page in the browser
(``PAGE_PATH``); such a page has a cookie of its own, which stays valid with the server.
"""

import os
import secrets
from http.cookies import SimpleCookie
from urllib.parse import parse_qsl, urlencode

from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.api.auth.gates.asset_token import scope_has_valid_asset_token
from kohakuterrarium.api.auth.gates.caller import came_another_way
from kohakuterrarium.api.auth.gates.entrance_mark import device_of
from kohakuterrarium.api.auth.gates.let_in_names import LetInNames
from kohakuterrarium.api.auth.gates.link_paths import LINK_PATHS
from kohakuterrarium.api.auth.gates.program_pass import JOIN_PATH, ProgramPasses
from kohakuterrarium.api.auth.gates.public_requests import refusal
from kohakuterrarium.hosting.desktop_launch import (
    COOKIE_NAME,
    LAUNCH_ENV,
    PAGE_PATH,
    QUERY_PARAM,
    new_launch_token,
)

_UNGATED_PATHS = frozenset({"/healthz", "/readyz", *LINK_PATHS})
_NO_STORE = {"Cache-Control": "no-store"}
_WINDOW_ONLY = (
    "This is the KohakuTerrarium app, which answers its own window. To open its page in a "
    "browser on this computer, run `kt web`. For a phone or another computer, open "
    "Settings > Phone and remote in the app. An agent such as Claude Code comes in with an "
    "invitation and kt-link."
)
# Bytes that a WebSocket may give as the reason of a close.
_LONGEST_REASON = 123
_NOT_SIGNED = "This request to join is not signed for this KohakuTerrarium, or too old."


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


def _cookie(scope: Scope) -> str:
    jar: SimpleCookie = SimpleCookie()
    try:
        jar.load(_header(scope, b"cookie"))
    except ValueError:
        return ""
    morsel = jar.get(COOKIE_NAME)
    return morsel.value if morsel else ""


def _is_own_page(scope: Scope) -> bool:
    """Whether no page of another address sent the request."""
    origin = _header(scope, b"origin")
    return not origin or origin.partition("//")[2] == _header(scope, b"host")


class LaunchTokenMiddleware:
    """Enforce :class:`LaunchGate` on HTTP requests and WebSocket handshakes.

    ``programs`` lets other programs of this user in; without it none can join.
    ``names`` judges those that came another way.
    """

    def __init__(
        self,
        app: ASGIApp,
        gate: LaunchGate,
        names: LetInNames,
        programs: ProgramPasses | None = None,
    ):
        self._app = app
        self._gate = gate
        self._names = names
        self._programs = programs

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self._app(scope, receive, send)
            return
        if device_of(scope) is not None:
            await self._app(scope, receive, send)
            return
        if scope["type"] == "http" and scope.get("path") in _UNGATED_PATHS:
            await self._app(scope, receive, send)
            return
        if self._gate.accepts_cookie(_cookie(scope)) and _is_own_page(scope):
            await self._app(scope, receive, send)
            return
        if self._programs is not None:
            if self._programs.accepts(scope):
                if scope["type"] == "http" and scope.get("path") == PAGE_PATH:
                    token = {"token": self._gate.page_token()}
                    await JSONResponse(token, 200, _NO_STORE)(scope, receive, send)
                    return
                await self._app(scope, receive, send)
                return
            if scope["type"] == "http" and scope.get("path") == JOIN_PATH:
                await self._join(scope, receive, send)
                return
        if scope["type"] == "http" and scope.get("method") == "GET":
            session = self._exchange(scope)
            if session is not None:
                await self._redirect(scope, send, session)
                return
        if came_another_way(HTTPConnection(scope)):
            await self._names(self._app, scope, receive, send)
        elif scope_has_valid_asset_token(scope):
            await self._app(scope, receive, send)
        else:
            await self._refuse(scope, receive, send, _WINDOW_ONLY)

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

    async def _join(self, scope: Scope, receive: Receive, send: Send) -> None:
        given = self._programs.join(scope) if scope["method"] == "POST" else None
        if given is None:
            await self._refuse(scope, receive, send, _NOT_SIGNED)
            return
        await JSONResponse({"pass": given}, 200, _NO_STORE)(scope, receive, send)

    async def _refuse(
        self, scope: Scope, receive: Receive, send: Send, message: str
    ) -> None:
        if scope["type"] == "websocket":
            # The server answers a close before the handshake with 403, by which the
            # VS Code extension knows that it has to join again.
            reason = message.encode("utf-8")[:_LONGEST_REASON].decode("utf-8", "ignore")
            await send({"type": "websocket.close", "code": 4401, "reason": reason})
            return
        wanted = {"X-Auth-Required": "launch"}
        answer = refusal(scope, "app_window_only", message, 401, wanted)
        await answer(scope, receive, send)


__all__ = [
    "COOKIE_NAME",
    "LAUNCH_ENV",
    "LaunchGate",
    "LaunchTokenMiddleware",
    "QUERY_PARAM",
]
