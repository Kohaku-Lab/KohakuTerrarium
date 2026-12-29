"""The addresses at which the desktop app answers without the cookie of its window.

The user's own proxy (Tailscale Serve, Caddy) leads such an address to the port of the app.
The user lets each one in by its name, once, and may take it away again.

A website can give a name of its own the address 127.0.0.1: the browser then asks the port
of the app under that name, and its page may send any header. So the name is the one in
``Host``, which a page cannot choose, and a ``Host`` with the port of the app is never one
of a proxy. ``X-Forwarded-Host`` counts only beside a ``Host`` of this computer: there it
comes from no page, because the browser would ask first and gets no leave.
"""

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from ipaddress import ip_address
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import Response
from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.api.auth.gates.asset_token import scope_has_valid_asset_token
from kohakuterrarium.api.auth.gates.public_requests import (
    LET_IN_SCOPE_KEY,
    PublicRequests,
    refusal,
)
from kohakuterrarium.utils.config_dir import for_strangers
from kohakuterrarium.utils.network.host_api import is_loopback

_NAME = re.compile(r"[a-z0-9_](?:[a-z0-9_.-]{0,251}[a-z0-9_])?", re.ASCII)
_KNOWN_PORTS = {"http": 80, "https": 443}
_OWN_PORT = (
    "This asks the KohakuTerrarium app at its own port {port} under the name {name}, as a "
    "website could do too, so it gets no answer. Have your proxy listen at another port: "
    "`tailscale serve --bg {port}`, for example, does so at 443."
)
_NAMELESS = (
    "This came to the KohakuTerrarium app through a proxy that does not say at which "
    "address it was asked. Have it pass on the Host, or send it as X-Forwarded-Host."
)
_NOT_LET_IN = (
    "The KohakuTerrarium app does not answer at {address} yet. If your own tunnel or proxy "
    "checks who gets in there, open Settings > Phone and remote in the app and press 'I "
    "protect it myself', or run `{command}`. Otherwise use 'Phone and remote' there, or set "
    "a login. {hint}"
)
_OTHER_PAGE = (
    "A page of another address has sent this. Open KohakuTerrarium itself: {address}. A "
    "proxy in front of it has to pass on the Host."
)

Run = Callable[[str, ASGIApp, Scope, Receive, Send], Awaitable[None]]


@dataclass(frozen=True)
class Asked:
    """The address at which a request asked for the app, as the browser has it."""

    name: str
    netloc: str
    address: str
    # Whether the browser itself connected to the port of the app, by that name.
    at_own_port: bool


def _parts(netloc: str) -> tuple[str, int | None]:
    """Name and port of ``netloc``; an empty name for one that cannot be a host."""
    try:
        parts = urlsplit(f"//{netloc.strip()}")
        name, port = (parts.hostname or "").rstrip(".").lower(), parts.port
    except ValueError:
        return "", None
    return (name if _NAME.fullmatch(name) or _is_address(name) else ""), port


def _is_address(text: str) -> bool:
    """Whether ``text`` is an IP address without a zone."""
    try:
        return not getattr(ip_address(text), "scope_id", None)
    except ValueError:
        return False


def name_in(text: str) -> str:
    """The name in an address somebody typed; empty for this computer's own or for none."""
    text = text.strip()
    name, _ = _parts(urlsplit(text).netloc if "://" in text else text)
    return "" if is_loopback(name) else name


def asked_at(scope: Scope) -> Asked | None:
    """The address a request asked for; None when only a proxy could know it."""
    headers = Headers(scope=scope)
    hosts = headers.getlist("host")
    name, port = _parts(hosts[0]) if len(hosts) == 1 else ("", None)
    server = scope.get("server") or ("", 0)
    at_own_port = (port or _KNOWN_PORTS["http"]) == server[1]
    if is_loopback(name):
        # The nearest proxy wrote the last one; what stands before it a visitor may have sent.
        forwarded = ",".join(headers.getlist("x-forwarded-host")).rpartition(",")[2]
        (name, port), at_own_port = _parts(forwarded), False
    if not name or is_loopback(name):
        return None
    said = headers.get("x-forwarded-proto", "").partition(",")[0].strip().lower()
    own = {"ws": "http", "wss": "https"}.get(scope["scheme"], scope["scheme"])
    scheme = said if said in _KNOWN_PORTS else own
    netloc = f"[{name}]" if ":" in name else name
    if port not in (None, _KNOWN_PORTS[scheme]):
        netloc = f"{netloc}:{port}"
    return Asked(name, netloc, f"{scheme}://{netloc}", at_own_port)


def _is_of_another_page(scope: Scope, name: str) -> bool:
    origins = Headers(scope=scope).getlist("origin")
    return any(_parts(origin.partition("//")[2])[0] != name for origin in origins)


class LetInNames:
    """What the app does with a request that came under another name or through a proxy.

    ``run`` hands a request to KT and can end it when its name is taken away.
    """

    def __init__(self, requests: PublicRequests, run: Run) -> None:
        self._requests = requests
        self._run = run

    async def __call__(
        self, app: ASGIApp, scope: Scope, receive: Receive, send: Send
    ) -> None:
        # A proxy runs on this computer; whoever asks through it does not sit there.
        seen = {**scope, "client": ("another-address", 0)}
        if self._requests.has_login():
            await app(seen, receive, send)
            return
        asked = asked_at(scope)
        refused = self._refusal(scope, asked)
        if refused is not None:
            await refused(scope, receive, send)
            return
        kept = [(key, value) for key, value in scope["headers"] if key != b"host"]
        seen["headers"] = [(b"host", asked.netloc.encode("ascii")), *kept]
        seen[LET_IN_SCOPE_KEY] = asked.name
        await self._run(asked.name, app, seen, receive, send)

    def _refusal(self, scope: Scope, asked: Asked | None) -> Response | None:
        if asked is None:
            return refusal(scope, "proxy_without_name", _NAMELESS)
        if asked.at_own_port:
            said = _OWN_PORT.format(port=scope["server"][1], name=asked.name)
            return refusal(scope, "own_port", said)
        # The frames of an extension have no name; their files carry a token instead.
        own = scope_has_valid_asset_token(scope)
        if not own and _is_of_another_page(scope, asked.name):
            said = _OTHER_PAGE.format(address=asked.address)
            return refusal(scope, "foreign_page", said)
        if asked.name in self._requests.names:
            return None
        self._requests.note_refused(asked.name, asked.address)
        command, hint = for_strangers(f"kt serve tunnel allow-public {asked.name}")
        said = _NOT_LET_IN.format(address=asked.address, command=command, hint=hint)
        return refusal(scope, "not_let_in", said.strip())


__all__ = ["Asked", "LetInNames", "asked_at", "name_in"]
