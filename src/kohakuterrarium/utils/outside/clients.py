"""One way to make an HTTP client, with the proxy and the certificates of the system.

The proxy is chosen for each request, so a client follows a proxy that the user switches
on or off. A connection that fails says what stood in the way, see ``launcher/outside``.
"""

import asyncio
import importlib
import socket
import sys
from functools import lru_cache
from types import ModuleType
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from kohakuterrarium.launcher.outside.proxies import ask, known_proxy, proxy_for
from kohakuterrarium.launcher.outside.told import why
from kohakuterrarium.launcher.outside.trust import trusted
from kohakuterrarium.launcher.outside.waiting import CONNECT_S, for_each_address

if TYPE_CHECKING:
    import httpx

_FOR_THE_WAY = ("limits", "http1", "http2")
_NO_CONNECTION = ("ConnectError", "ConnectTimeout", "ProxyError")


def async_client(**given: Any) -> "httpx.AsyncClient":
    """An ``httpx.AsyncClient`` for the outside; ``given`` is what it takes.

    One with a ``transport`` of its own keeps it.
    """
    httpx = importlib.import_module("httpx")
    return httpx.AsyncClient(**with_transport(httpx, given))


def client(**given: Any) -> "httpx.Client":
    """As :func:`async_client`, for code without an event loop."""
    httpx = importlib.import_module("httpx")
    return httpx.Client(**with_transport(httpx, given, blocking=True))


def sdk_client(name: str, **given: Any) -> Any:
    """The client for ``http_client`` of the SDK ``name``: ``openai`` or ``anthropic``."""
    sdk = importlib.import_module(name)
    kind = sdk.DefaultAsyncHttpxClient
    owners = (base.__module__.partition(".")[0] for base in kind.__mro__)
    library = next(name for name in owners if name.startswith("httpx"))
    limits = sdk.DEFAULT_CONNECTION_LIMITS
    ready = {"limits": limits, "socket_options": _kept_alive(), **given}
    return kind(**with_transport(sys.modules[library], ready))


def with_transport(
    library: ModuleType, given: dict[str, Any], blocking: bool = False
) -> dict[str, Any]:
    """What a client of ``library`` is ``given``, with the transport for the outside."""
    given = dict(given)
    options = {name: given[name] for name in _FOR_THE_WAY if name in given}
    if socket_options := given.pop("socket_options", None):
        options["socket_options"] = socket_options
    if given.get("transport") is None:
        given["transport"] = _transports(library)[blocking](options)
    return given


def _kept_alive() -> list[tuple[int, int, int]]:
    """Signs of life each minute: a company's network drops a silent connection."""
    names = {"TCP_KEEPINTVL": 60, "TCP_KEEPCNT": 5, "TCP_KEEPIDLE": 60}
    known = [(getattr(socket, name, None), value) for name, value in names.items()]
    return [
        (socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1),
        *((socket.IPPROTO_TCP, name, value) for name, value in known if name),
    ]


class _Ways:
    """The transports of one client, by proxy."""

    kind: Any
    library: ModuleType

    def __init__(self, options: dict[str, Any]) -> None:
        self._options = options
        self._made: dict[str, Any] = {}
        self._context: Any = None

    def _to(self, proxy: str) -> Any:
        if proxy not in self._made:
            self._context = self._context or trusted()
            self._made[proxy] = self.kind(
                verify=self._context, proxy=proxy or None, **self._options
            )
        return self._made[proxy]

    @staticmethod
    def _hurry(request: Any, tried_in_turn: str = "") -> None:
        """Wait for the connection no longer than :data:`CONNECT_S`.

        ``tried_in_turn`` is the address whose hosts a blocking connection tries.
        """
        timeout = dict(request.extensions.get("timeout") or {})
        given = timeout.get("connect")
        longest = CONNECT_S if given is None else min(given, CONNECT_S)
        if tried_in_turn:
            to = urlsplit(tried_in_turn)
            longest = for_each_address(to.hostname or "", to.port, longest)
        timeout["connect"] = longest
        request.extensions = {**request.extensions, "timeout": timeout}

    def _failed(self, error: Exception, request: Any, proxy: str) -> Exception | None:
        """``error`` with the reason in its text and as ``way``; None for another one."""
        kind = type(error)
        if kind.__name__ not in _NO_CONNECTION:
            return None
        way = why(error, str(request.url), proxy)
        told = kind(way.plain(), request=request)
        told.way = way
        return told

    def _wants_sign_in(self, answer: Any, request: Any, proxy: str) -> Exception | None:
        """The error for an address without TLS, where the proxy answers itself."""
        if answer.status_code != 407 or not proxy:
            return None
        refused = self.library.ProxyError("407 Proxy Authentication Required")
        return self._failed(refused, request, proxy)


@lru_cache(maxsize=None)
def _transports(library: ModuleType) -> tuple[type, type]:
    """The transports for ``httpx`` or a library made from it: async, and blocking."""

    class Outside(_Ways, library.AsyncBaseTransport):
        kind = library.AsyncHTTPTransport

        async def handle_async_request(self, request: Any) -> Any:
            url = str(request.url)
            proxy = known_proxy(url)
            if proxy is None:
                proxy = await asyncio.to_thread(ask, url)
            self._hurry(request)
            try:
                answer = await self._to(proxy).handle_async_request(request)
            except library.TransportError as error:
                if told := self._failed(error, request, proxy):
                    raise told from error
                raise
            if told := self._wants_sign_in(answer, request, proxy):
                await answer.aclose()
                raise told
            return answer

        async def aclose(self) -> None:
            for way in self._made.values():
                await way.aclose()

    class BlockingOutside(_Ways, library.BaseTransport):
        kind = library.HTTPTransport

        def handle_request(self, request: Any) -> Any:
            proxy = proxy_for(str(request.url))
            self._hurry(request, proxy or str(request.url))
            try:
                answer = self._to(proxy).handle_request(request)
            except library.TransportError as error:
                if told := self._failed(error, request, proxy):
                    raise told from error
                raise
            if told := self._wants_sign_in(answer, request, proxy):
                answer.close()
                raise told
            return answer

        def close(self) -> None:
            for way in self._made.values():
                way.close()

    for kind in (Outside, BlockingOutside):
        kind.library = library
    return Outside, BlockingOutside


__all__ = ["async_client", "client", "sdk_client", "with_transport"]
