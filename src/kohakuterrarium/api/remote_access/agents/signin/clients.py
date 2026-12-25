"""Which program wants to sign in: one that registers itself, or one with an identity
document at an https address (Client ID Metadata Documents)."""

import asyncio
import ipaddress
import json
import socket
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import SplitResult, urlsplit, urlunsplit

import httpx
from mcp.shared.auth import InvalidRedirectUriError, OAuthClientInformationFull
from pydantic import AnyUrl, ValidationError

from kohakuterrarium.launcher.outside.proxies import proxy_for
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.outside.clients import async_client

logger = get_logger(__name__)

_LOOPBACK = frozenset({"localhost", "127.0.0.1", "[::1]"})
# Return addresses that would run something in the browser instead of leaving the page.
_NO_RETURN = frozenset({"javascript", "data", "vbscript", "blob", "file", "about"})
_FETCH_SECONDS = 5
_MAX_DOCUMENT = 64 * 1024
_FRESH_SECONDS = 3600
# Programs that registered and were not allowed yet, and documents in memory.
_REMEMBERED = 200
_FETCHES = 4


class Client(OAuthClientInformationFull):
    """A program as it described itself."""

    def validate_redirect_uri(self, redirect_uri: AnyUrl | None) -> AnyUrl:
        """One of its own return addresses; a program on a computer picks any port."""
        known = [
            uri for uri in self.redirect_uris or [] if uri.scheme not in _NO_RETURN
        ]
        if redirect_uri is None and len(known) == 1:
            return known[0]
        for mine in known:
            if redirect_uri == mine:
                return mine
            if (
                redirect_uri is not None
                and mine.scheme == "http"
                and mine.host in _LOOPBACK
                and redirect_uri.username is None
                and redirect_uri.password is None
                and (redirect_uri.scheme, redirect_uri.host, redirect_uri.path)
                == (mine.scheme, mine.host, mine.path)
            ):
                return redirect_uri
        raise InvalidRedirectUriError("this return address is not one of the program's")

    def validate_scope(self, requested_scope: str | None) -> list[str]:
        """KT has no scopes; whatever a program asks for changes nothing."""
        return requested_scope.split() if requested_scope else []


def shown_place(redirect_uri: AnyUrl) -> str:
    """Where a browser goes back to, as people are shown it."""
    host = redirect_uri.host or ""
    if redirect_uri.scheme in ("http", "https"):
        return host
    return f"{redirect_uri.scheme}://{host}"


class NoDocumentError(Exception):
    """An address holds no identity that can be used."""


def read_document(url: str, content: bytes) -> Client:
    """The program a document describes, which has to name its own address."""
    try:
        data = json.loads(content)
        if not isinstance(data, dict) or data.get("client_id") != url:
            raise NoDocumentError("it names another address")
        methods = data.get("token_endpoint_auth_methods_supported")
        offered = methods or [data.get("token_endpoint_auth_method", "none")]
        if "none" not in offered or "client_secret" in data:
            raise NoDocumentError("it signs in with a secret")
        return Client.model_validate({**data, "token_endpoint_auth_method": "none"})
    except (ValueError, ValidationError, RecursionError) as exc:
        raise NoDocumentError(str(exc)) from exc


def is_document_address(client_id: str) -> SplitResult | None:
    """The parts of an https address that may hold an identity document."""
    try:
        url = urlsplit(client_id)
        if url.port not in (None, 443):
            return None
    except ValueError:
        return None
    plain = url.username is None and url.password is None and not url.fragment
    if url.scheme != "https" or not url.hostname or url.path in ("", "/"):
        return None
    return url if plain and len(client_id) <= 2048 else None


async def _public_address(host: str) -> str:
    """An address of ``host`` on the internet; one inside a network is refused."""
    found = await asyncio.get_running_loop().getaddrinfo(
        host, 443, type=socket.SOCK_STREAM
    )
    addresses = [ipaddress.ip_address(row[4][0].partition("%")[0]) for row in found]
    if not addresses or not all(one.is_global for one in addresses):
        raise NoDocumentError("it is not on the internet")
    return str(addresses[0])


async def fetch_document(url: str) -> bytes:
    """Read an identity document, never from this computer or its network."""
    parts = is_document_address(url)
    if parts is None:
        raise NoDocumentError("not an address of a document")
    target, headers, extensions = url, {"Accept": "application/json"}, {}
    if not await asyncio.to_thread(proxy_for, url):
        # The address that was looked at is the one that is asked.
        address = await _public_address(parts.hostname)
        netloc = f"[{address}]" if ":" in address else address
        target = urlunsplit(parts._replace(netloc=netloc))
        headers["Host"] = parts.hostname
        extensions = {"sni_hostname": parts.hostname}
    async with async_client(timeout=_FETCH_SECONDS) as http:
        async with http.stream(
            "GET", target, headers=headers, extensions=extensions
        ) as answer:
            if answer.status_code != 200:
                raise NoDocumentError(f"status {answer.status_code}")
            content = b""
            async for chunk in answer.aiter_bytes():
                content += chunk
                if len(content) > _MAX_DOCUMENT:
                    raise NoDocumentError("too long")
            return content


class Clients:
    """The programs that may ask to come in now."""

    def __init__(
        self,
        allowed: Callable[[str], dict[str, Any] | None],
        fetch: Callable[[str], Awaitable[bytes]] = fetch_document,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._allowed = allowed
        self._fetch = fetch
        self._clock = clock
        self._registered: OrderedDict[str, Client] = OrderedDict()
        self._documents: OrderedDict[str, tuple[float, Client]] = OrderedDict()
        self._fetching = asyncio.Semaphore(_FETCHES)

    def register(self, info: OAuthClientInformationFull) -> None:
        """Remember a program that registered itself; the oldest one makes room."""
        client = Client.model_validate(info.model_dump())
        self._registered[client.client_id] = client
        while len(self._registered) > _REMEMBERED:
            self._registered.popitem(last=False)

    async def get(self, client_id: str) -> Client | None:
        """The program with this id, or None."""
        if client_id in self._registered:
            return self._registered[client_id]
        known = self._allowed(client_id)
        if is_document_address(client_id) is None:
            return Client.model_validate(known) if known else None
        read_at, document = self._documents.get(client_id, (0.0, None))
        if document is not None and self._clock() - read_at < _FRESH_SECONDS:
            return document
        try:
            async with self._fetching:
                content = await asyncio.wait_for(
                    self._fetch(client_id), _FETCH_SECONDS + 1
                )
            document = read_document(client_id, content)
        except (NoDocumentError, httpx.HTTPError, OSError, asyncio.TimeoutError) as exc:
            logger.warning("No identity of an agent", at=client_id, error=str(exc))
            return Client.model_validate(known) if known else None
        self._documents[client_id] = (self._clock(), document)
        while len(self._documents) > _REMEMBERED:
            self._documents.popitem(last=False)
        return document


__all__ = [
    "Client",
    "Clients",
    "NoDocumentError",
    "fetch_document",
    "is_document_address",
    "read_document",
    "shown_place",
]
