"""The connections of dulwich, the git in Python, on the way of ``launcher/outside``."""

from functools import partial
from typing import Any
from urllib.parse import unquote, urlsplit, urlunsplit

from kohakuterrarium.launcher.outside.proxies import SOMEWHERE, proxy_for
from kohakuterrarium.launcher.outside.trust import trusted
from kohakuterrarium.launcher.outside.waiting import CONNECT_S
from kohakuterrarium.utils.deferred import deferred, deferred_module

urllib3 = deferred_module("urllib3")
socks_manager = deferred("urllib3.contrib.socks:SOCKSProxyManager")

_SILENCE_S = 60.0


def lead_dulwich() -> None:
    """Let every connection of dulwich take the proxy and certificates of the system."""
    from dulwich import client  # noqa: PLC0415 - dulwich takes long to import

    make = client.default_urllib3_manager
    if not isinstance(make, partial):
        client.default_urllib3_manager = partial(_manager, make)


def _manager(
    make: Any, config: Any = None, *args: Any, base_url: str | None = None, **given: Any
) -> Any:
    pool = partial(_pool, proxy_for(base_url or SOMEWHERE))
    given |= {"pool_manager_cls": pool, "proxy_manager_cls": pool}
    return make(config, base_url=base_url, **given)


def _pool(proxy: str, *_of_dulwich: Any, headers: Any = None, **given: Any) -> Any:
    given.pop("proxy_headers", None)
    given.setdefault("timeout", urllib3.Timeout(connect=CONNECT_S, read=_SILENCE_S))
    given["retries"] = urllib3.Retry(1, connect=0)
    if given.get("cert_reqs") != "CERT_NONE" and not given.get("ca_certs"):
        given["ssl_context"] = trusted()
    if not proxy:
        return urllib3.PoolManager(headers=headers, **given)
    if proxy.startswith("socks"):
        return socks_manager(proxy, headers=headers, **given)
    parts = urlsplit(proxy)
    if parts.username:
        login = f"{unquote(parts.username)}:{unquote(parts.password or '')}"
        given["proxy_headers"] = urllib3.make_headers(proxy_basic_auth=login)
        proxy = urlunsplit(parts._replace(netloc=parts.netloc.rpartition("@")[2]))
    return urllib3.ProxyManager(proxy, headers=headers, **given)


__all__ = ["lead_dulwich"]
