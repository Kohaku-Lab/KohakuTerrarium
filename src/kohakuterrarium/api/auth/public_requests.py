"""Refuse requests from the internet while this server has no login.

A tunnel or proxy that somebody points at KT's own port makes every visitor look
like a program on this computer. What gives such a request away is the public name
it asked for, or the headers the tunnel adds. A server with a host token or with
required accounts answers it; a server without either refuses, unless
``refuse_public_without_login`` is off.
"""

from ipaddress import ip_address
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.api.auth.config import AuthConfig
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
    "internet. On the computer, open Settings > Use from outside (or run "
    "`kt serve tunnel`), or set a login first. To allow such requests anyway, set "
    "refuse_public_without_login = false under [auth] in config.toml."
)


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


class PublicRequestMiddleware:
    """Answer requests from the internet only when a login protects the server."""

    def __init__(self, app: ASGIApp):
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket") and self._refuses(scope):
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

    @staticmethod
    def _refuses(scope: Scope) -> bool:
        cfg = scope["app"].state.auth_config
        return (
            cfg.refuse_public_without_login
            and not is_protected(cfg)
            and device_of(scope) is None
            and scope.get("path") not in _UNGATED_PATHS
            and came_from_public(scope)
        )


__all__ = [
    "PublicRequestMiddleware",
    "came_from_public",
    "host_name",
    "is_protected",
]
