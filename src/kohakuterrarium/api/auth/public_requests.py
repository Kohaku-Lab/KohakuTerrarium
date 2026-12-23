"""Refuse requests from the internet while this server has no login.

A tunnel or proxy that somebody points at KT's own port makes every visitor look
like a program on this computer. What gives such a request away is the public name
it asked for, or the headers the tunnel adds. A server with a host token or with
required accounts answers it; a server without either refuses, until its owner says
that something else guards it (``refuse_public_without_login`` is then off).
"""

import dataclasses
import time
from collections.abc import Callable
from typing import Any
from ipaddress import ip_address
from urllib.parse import urlsplit

from starlette.datastructures import Headers, State
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.config_write import write_auth_section
from kohakuterrarium.api.auth.entrance_mark import device_of

_UNGATED_PATHS = frozenset({"/healthz", "/readyz"})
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
    "internet. If something else already checks who gets in, open Settings > Use from "
    "outside on the computer and press 'I protect it myself', or run "
    "`kt serve tunnel allow-public`. Otherwise use 'Use from outside' there, or set a "
    "login."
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


def _is_public_name(netloc: str) -> bool:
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


def _is_public_address(text: str) -> bool:
    for candidate in (text, host_name(text)):
        try:
            return ip_address(candidate).is_global
        except ValueError:
            continue
    return False


def came_from_public(scope: Scope) -> bool:
    """Whether a request reached KT's own port through a public address."""
    headers = Headers(scope=scope)
    names = headers.getlist("host") + headers.getlist("x-forwarded-host")
    return (
        any(name in headers for name in _TUNNEL_HEADERS)
        or any(_is_public_name(part) for name in names for part in name.split(","))
        or any(_is_public_address(a) for a in _forwarded_addresses(headers))
    )


def is_protected(cfg: AuthConfig) -> bool:
    """Whether a caller must log in before the API answers."""
    return cfg.host_token_enabled or cfg.multi_user == "required"


def _public_name(scope: Scope) -> str:
    """The public name a request asked for; empty when it names none."""
    headers = Headers(scope=scope)
    names = headers.getlist("x-forwarded-host") + headers.getlist("host")
    parts = [part for name in names for part in name.split(",")]
    return next((host_name(p) for p in parts if _is_public_name(p)), "")[:_MAX_NAME]


class PublicRequests:
    """What a server without a login does with requests from the internet.

    ``state`` is the application's, which holds the login settings in force.
    """

    def __init__(self, state: State) -> None:
        self._state = state
        self._refused: dict[str, Any] | None = None
        self.on_change: Callable[[], None] = lambda: None

    def refuses(self) -> bool:
        cfg = self._state.auth_config
        return cfg.refuse_public_without_login and not is_protected(cfg)

    def note_refused(self, name: str) -> None:
        """Keep the last refusal, so that a page can offer to let such requests in."""
        now, last = time.time(), self._refused
        if last and last["name"] == name and now - last["at"] < _SAME_NAME_SECONDS:
            return
        self._refused = {"name": name, "at": now}
        self.on_change()

    def allow(self, allowed: bool) -> None:
        """Let such requests in, or refuse them again; kept in ``config.toml``."""
        change = {"refuse_public_without_login": not allowed}
        write_auth_section(change)
        self._state.auth_config = dataclasses.replace(self._state.auth_config, **change)
        self._refused = None
        self.on_change()

    def status(self) -> dict[str, Any]:
        """What a page shows; ``login`` says that a login decides instead."""
        cfg = self._state.auth_config
        return {
            "login": is_protected(cfg),
            "allowed": not cfg.refuse_public_without_login,
            "refused": self._refused,
        }


class PublicRequestMiddleware:
    """Answer requests from the internet only when something protects the server."""

    def __init__(self, app: ASGIApp, requests: PublicRequests):
        self._app = app
        self._requests = requests

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket") and self._refuses(scope):
            self._requests.note_refused(_public_name(scope))
            wants_page = "text/html" in Headers(scope=scope).get("accept", "")
            answer = (
                PlainTextResponse(REFUSAL, 403)
                if wants_page
                else JSONResponse(
                    {"detail": {"error": "public_without_login", "message": REFUSAL}},
                    403,
                )
            )
            await answer(scope, receive, send)
            return
        await self._app(scope, receive, send)

    def _refuses(self, scope: Scope) -> bool:
        return (
            self._requests.refuses()
            and device_of(scope) is None
            and scope.get("path") not in _UNGATED_PATHS
            and came_from_public(scope)
        )


__all__ = [
    "PublicRequestMiddleware",
    "PublicRequests",
    "came_from_public",
    "host_name",
    "is_protected",
]
