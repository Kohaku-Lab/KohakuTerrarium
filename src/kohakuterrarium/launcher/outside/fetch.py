"""The launcher's requests, with nothing but Python itself."""

import http.client
import io
import socket
import ssl
import urllib.error
import urllib.request
from functools import partial
from typing import Any
from urllib.parse import unquote, urlsplit

from kohakuterrarium.launcher.outside.filters import may_be_a_filter, shown_instead
from kohakuterrarium.launcher.outside.proxies import proxy_for
from kohakuterrarium.launcher.outside.told import NOT_ALLOWED, Way, why
from kohakuterrarium.launcher.outside.trust import trusted
from kohakuterrarium.launcher.outside.waiting import CONNECT_S, for_each_address


class NotReachedError(urllib.error.URLError):
    """Nobody answered; ``way`` says what stood in between."""

    def __init__(self, way: Way) -> None:
        super().__init__(way.plain())
        self.way = way

    def __str__(self) -> str:
        return self.way.plain()


class _Connection(http.client.HTTPSConnection):
    """One that waits shorter for the connection than for an answer."""

    def __init__(self, *args: Any, within: float = CONNECT_S, **given: Any) -> None:
        super().__init__(*args, **given)
        self._within = within

    def connect(self) -> None:
        silence = self.timeout
        self.timeout = for_each_address(
            self.host, self.port, min(silence or self._within, self._within)
        )
        try:
            super().connect()
        finally:
            self.timeout = silence
        self.sock.settimeout(silence)


class _SocksConnection(http.client.HTTPSConnection):
    """One through the SOCKS proxy at ``proxy``, which looks up the name."""

    def __init__(
        self,
        *args: Any,
        proxy: str,
        context: ssl.SSLContext,
        within: float = CONNECT_S,
        **given: Any,
    ) -> None:
        super().__init__(*args, context=context, **given)
        self._proxy, self._trusted, self._within = proxy, context, within

    def connect(self) -> None:
        way = _socks_socket(self._proxy)
        way.settimeout(min(self.timeout or self._within, self._within))
        try:
            way.connect((self.host, self.port))
            self.sock = self._trusted.wrap_socket(way, server_hostname=self.host)
        except OSError:
            way.close()
            raise
        self.sock.settimeout(self.timeout)


def _socks_socket(proxy: str) -> socket.socket:
    try:
        import socks  # noqa: PLC0415 - an older runtime of the apps lacks it
    except ImportError as error:
        raise OSError("this installation of KT knows no SOCKS proxies") from error
    parts, way = urlsplit(proxy), socks.socksocket()
    login = [
        unquote(word) if word else None for word in (parts.username, parts.password)
    ]
    way.set_proxy(socks.SOCKS5, parts.hostname, parts.port or 1080, True, *login)
    return way


class _Https(urllib.request.HTTPSHandler):
    def __init__(self, context: ssl.SSLContext, proxy: str, within: float) -> None:
        super().__init__(context=context)
        self._trusted, self._kind = context, partial(_Connection, within=within)
        if proxy.startswith("socks"):
            self._kind = partial(_SocksConnection, proxy=proxy, within=within)

    def https_open(self, request: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(self._kind, request, context=self._trusted)


def opened(
    request: urllib.request.Request, *, timeout: float, connect: float = CONNECT_S
) -> Any:
    """The answer to ``request``; ``timeout`` is the longest silence in seconds, and
    ``connect`` the longest wait for the connection.

    Raises:
        NotReachedError: nobody answered, or a filter in place of the address.
        urllib.error.HTTPError: the answer says no.
    """
    proxy = proxy_for(request.full_url)
    tunnel = {} if not proxy or proxy.startswith("socks") else {"https": proxy}
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler(tunnel),
        _Https(trusted(), proxy, connect),
    )
    try:
        return opener.open(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        if error.code == 407 and proxy:
            raise NotReachedError(why(error, request.full_url, proxy)) from error
        if not may_be_a_filter(error.code, error.headers):
            raise
        page = error.read()
        if came := shown_instead(page.decode(errors="replace")):
            host = urlsplit(request.full_url).hostname or ""
            raise NotReachedError(Way(NOT_ALLOWED, host, said=came)) from error
        raise urllib.error.HTTPError(
            error.url, error.code, error.msg, error.headers, io.BytesIO(page)
        ) from error
    except (OSError, http.client.HTTPException) as error:
        raise NotReachedError(why(error, request.full_url, proxy)) from error


__all__ = ["NotReachedError", "opened"]
