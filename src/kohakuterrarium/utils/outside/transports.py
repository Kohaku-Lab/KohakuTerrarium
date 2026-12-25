"""How a request of an HTTP client goes out: by its proxy, trusting what the system does."""

import asyncio
from collections.abc import Callable
from functools import lru_cache
from types import ModuleType
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.launcher.outside.filters import may_be_a_filter, shown_instead
from kohakuterrarium.launcher.outside.proxies import ask, known_proxy, proxy_for
from kohakuterrarium.launcher.outside.told import NOT_ALLOWED, Way, why
from kohakuterrarium.launcher.outside.trust import trusted
from kohakuterrarium.launcher.outside.waiting import CONNECT_S, for_each_address

_NO_CONNECTION = ("ConnectError", "ConnectTimeout", "ProxyError")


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
        return self._told(kind, why(error, str(request.url), proxy), request)

    @staticmethod
    def _told(kind: Callable[..., Exception], way: Way, request: Any) -> Exception:
        told = kind(way.plain(), request=request)
        told.way = way
        return told

    def _wants_sign_in(self, answer: Any, request: Any, proxy: str) -> Exception | None:
        """The error for an address without TLS, where the proxy answers itself."""
        if answer.status_code != 407 or not proxy:
            return None
        refused = self.library.ProxyError("407 Proxy Authentication Required")
        return self._failed(refused, request, proxy)

    def _read(self, answer: Any, body: bytes, request: Any) -> Any:
        """``answer`` with its ``body``; raises when that is the page of a filter."""
        given = {"headers": answer.headers, "extensions": answer.extensions}
        page = self.library.Response(answer.status_code, content=body, **given).text
        if came := shown_instead(page):
            way = Way(NOT_ALLOWED, request.url.host, said=came)
            raise self._told(self.library.ConnectError, way, request)
        whole = self.library.ByteStream(body)
        return self.library.Response(answer.status_code, stream=whole, **given)


def _unsure(answer: Any, request: Any) -> bool:
    accept = request.headers.get("accept", "")
    return may_be_a_filter(answer.status_code, answer.headers, accept)


@lru_cache(maxsize=None)
def transports_for(library: ModuleType) -> tuple[type, type]:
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
            if _unsure(answer, request):
                body = b"".join([part async for part in answer.stream])
                await answer.aclose()
                return self._read(answer, body, request)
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
            if _unsure(answer, request):
                body = b"".join(answer.stream)
                answer.close()
                return self._read(answer, body, request)
            return answer

        def close(self) -> None:
            for way in self._made.values():
                way.close()

    for kind in (Outside, BlockingOutside):
        kind.library = library
    return Outside, BlockingOutside


__all__ = ["transports_for"]
