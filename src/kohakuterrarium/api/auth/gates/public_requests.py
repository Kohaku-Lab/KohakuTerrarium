"""Refuse requests from the internet while this server has no login.

A tunnel or proxy that somebody points at KT's own port makes every visitor look
like a program on this computer. What gives such a request away is the public name
it asked for, or the headers the tunnel adds. A server with a host token or with
required accounts answers it; a server without either refuses, until its owner says
that something else guards it (``refuse_public_without_login`` is then off).

The desktop app goes by names instead (``let_in_names.py``): that setting opens nothing
there, and a request under a name the user let in is marked with ``LET_IN_SCOPE_KEY``.
"""

import time
from collections.abc import Callable
from typing import Any
from ipaddress import ip_address
from urllib.parse import urlsplit

from starlette.datastructures import Headers, State
from starlette.responses import JSONResponse, PlainTextResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.api.auth.config_write import write_auth_section
from kohakuterrarium.api.auth.gates.entrance_mark import device_of
from kohakuterrarium.api.auth.gates.link_paths import LINK_PATHS
from kohakuterrarium.utils.config_dir import for_strangers
from kohakuterrarium.api.auth.config import changed

LET_IN_SCOPE_KEY = "kohakuterrarium.let_in"
_UNGATED_PATHS = frozenset({"/healthz", "/readyz", *LINK_PATHS})
# Headers that only a public tunnel or content network adds.
_TUNNEL_HEADERS = (
    "cf-connecting-ip",
    "cf-ray",
    "cdn-loop",
    "tailscale-funnel-request",
)
_PRIVATE_SUFFIXES = (
    ".home",
    ".home.arpa",
    ".internal",
    ".intranet",
    ".lan",
    ".local",
    ".localdomain",
    ".localhost",
    ".test",
    # Names inside a Tailscale network; its public Funnel adds a header of its own.
    ".ts.net",
)
REFUSAL = (
    "This KohakuTerrarium has no login, so it does not answer requests from the "
    "internet. If something else already checks who gets in, open Settings > Phone "
    "and remote on the computer and press 'I protect it myself', or run "
    "`{command}`. Otherwise use 'Phone and remote' there, or set a "
    "login. {hint}"
)
# A page is told again about the same name only after this long.
_SAME_NAME_SECONDS = 60
_MAX_NAME = 253


def host_name(netloc: str) -> str:
    """The name in a ``Host`` value, without port, brackets and trailing dot."""
    try:
        name = urlsplit(f"//{netloc.strip()}").hostname or ""
    except ValueError:
        return ""
    return name.rstrip(".").lower()


def is_public_name(netloc: str) -> bool:
    """Whether a ``Host`` value is a name of the public internet; addresses are not."""
    name = host_name(netloc)
    try:
        ip_address(name)
    except ValueError:
        return "." in name and not name.endswith(_PRIVATE_SUFFIXES)
    return False


def _forwarded_addresses(headers: Headers) -> list[str]:
    values = headers.getlist("x-forwarded-for") + headers.getlist("x-real-ip")
    found = [part.strip() for value in values for part in value.split(",")]
    for value in headers.getlist("forwarded"):
        for pair in value.replace(",", ";").split(";"):
            key, _, address = pair.strip().partition("=")
            if key.lower() == "for":
                found.append(address.strip('"'))
    return found


def is_public_address(text: str) -> bool:
    """Whether ``text`` is an address of the public internet, with or without a port."""
    for candidate in (text, host_name(text)):
        try:
            address = ip_address(candidate)
        except ValueError:
            continue
        # An IPv4 address that is written as an IPv6 one.
        return (getattr(address, "ipv4_mapped", None) or address).is_global
    return False


def came_from_public(scope: Scope) -> bool:
    """Whether a request reached KT's own port through a public address."""
    headers = Headers(scope=scope)
    names = headers.getlist("host") + headers.getlist("x-forwarded-host")
    return (
        any(name in headers for name in _TUNNEL_HEADERS)
        or any(is_public_name(part) for name in names for part in name.split(","))
        or any(is_public_address(a) for a in _forwarded_addresses(headers))
    )


def _public_name(scope: Scope) -> str:
    """The public name a request asked for; empty when it names none."""
    headers = Headers(scope=scope)
    names = headers.getlist("x-forwarded-host") + headers.getlist("host")
    parts = [part for name in names for part in name.split(",")]
    return next((host_name(p) for p in parts if is_public_name(p)), "")[:_MAX_NAME]


def refusal(
    scope: Scope,
    error: str,
    message: str,
    status: int = 403,
    headers: dict[str, str] | None = None,
) -> Response:
    """A refusal with its reason: plain text for a person, JSON for a program."""
    if "text/html" in Headers(scope=scope).get("accept", ""):
        return PlainTextResponse(message, status, headers)
    said = {"detail": {"error": error, "message": message}}
    return JSONResponse(said, status, headers)


class PublicRequests:
    """What a server without a login does with requests from the internet.

    ``state`` is the application's, which holds the login settings in force.
    """

    def __init__(self, state: State) -> None:
        self._state = state
        # Set for the server of the desktop app.
        self.is_app = False
        self._refused: dict[str, Any] | None = None
        self.on_change: Callable[[], None] = lambda: None

    def refuses(self) -> bool:
        cfg = self._state.auth_config
        return cfg.refuse_public_without_login and not cfg.guards_every_request

    def has_login(self) -> bool:
        """Whether a login decides who gets in, and none of what is kept here."""
        return self._state.auth_config.guards_every_request

    @property
    def names(self) -> tuple[str, ...]:
        """The names under which the app answers through a proxy of the user."""
        return self._state.auth_config.app_names

    def note_refused(self, name: str, address: str = "") -> None:
        """Keep the last refusal, so that a page can offer to let such requests in."""
        now, last = time.time(), self._refused
        if last and last["name"] == name and now - last["at"] < _SAME_NAME_SECONDS:
            return
        self._refused = {"name": name, "address": address, "at": now}
        self.on_change()

    def refuse(self, scope: Scope) -> Response:
        """The answer to a request that is not let in, which is noted."""
        self.note_refused(_public_name(scope))
        command, hint = for_strangers("kt serve tunnel allow-public")
        said = REFUSAL.format(command=command, hint=hint).strip()
        return refusal(scope, "public_without_login", said)

    def allow(self, allowed: bool) -> None:
        """Let such requests in, or refuse them again; kept in ``config.toml``."""
        self._change(refuse_public_without_login=not allowed)

    def let_in(self, name: str) -> None:
        """Have the app answer under ``name``; kept in ``config.toml``."""
        self._change(app_names=tuple(sorted({*self.names, name})))

    def take_away(self, name: str = "") -> None:
        """Have the app answer under ``name`` no more, or without one under none."""
        left = tuple(one for one in self.names if name and one != name)
        self._change(app_names=left)

    def _change(self, **values: Any) -> None:
        kept = {k: list(v) if isinstance(v, tuple) else v for k, v in values.items()}
        write_auth_section(kept)
        self._state.auth_config = changed(self._state.auth_config, **values)
        self._refused = None
        self.on_change()

    def status(self) -> dict[str, Any]:
        """What a page shows; ``login`` says that a login decides instead.

        The app lets in the ``names`` and nothing else.
        """
        unguarded = not self._state.auth_config.refuse_public_without_login
        names = list(self.names) if self.is_app else []
        return {
            "login": self.has_login(),
            "allowed": bool(names) if self.is_app else unguarded,
            "refused": self._refused,
            "app": self.is_app,
            "names": names,
        }


class PublicRequestMiddleware:
    """Answer requests from the internet only when something protects the server."""

    def __init__(self, app: ASGIApp, requests: PublicRequests):
        self._app = app
        self._requests = requests

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket") and self._refuses(scope):
            await self._requests.refuse(scope)(scope, receive, send)
            return
        await self._app(scope, receive, send)

    def _refuses(self, scope: Scope) -> bool:
        return (
            self._requests.refuses()
            and device_of(scope) is None
            and LET_IN_SCOPE_KEY not in scope
            and scope.get("path") not in _UNGATED_PATHS
            and came_from_public(scope)
        )


__all__ = [
    "LET_IN_SCOPE_KEY",
    "PublicRequestMiddleware",
    "PublicRequests",
    "came_from_public",
    "host_name",
    "is_public_address",
    "is_public_name",
    "refusal",
]
