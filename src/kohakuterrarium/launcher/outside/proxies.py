"""Which proxy leads to an address: the one of the environment, else of the system."""

import ipaddress
import sys
import time
import urllib.request
from urllib.parse import urlsplit

from kohakuterrarium.launcher.outside import desktop, pac

# Stands for any address of the internet.
SOMEWHERE = "https://github.com/"
_KEEP_S = 60.0
_SCHEMES = {"ws": "http", "wss": "https"}
# Clients know few of these, and what serves the older kinds serves the newer too. The
# proxy looks up the names: a closed network often knows none of the outside.
_SOCKS = ("socks", "socks4", "socks4a", "socks5")

_asked: dict[str, tuple[float, str]] = {}


def proxy_for(url: str) -> str:
    """The proxy to ``url`` with its sign-in, or ``""``; may block for seconds."""
    known = known_proxy(url)
    return ask(url) if known is None else known


def known_proxy(url: str) -> str | None:
    """As :func:`proxy_for`, at once; None while the system has to be asked."""
    parts = urlsplit(url)
    scheme, host = _SCHEMES.get(parts.scheme, parts.scheme), parts.hostname or ""
    if not host or is_here(host):
        return ""
    given = urllib.request.getproxies_environment()
    if spared(host, parts.port, given.get("no", "")):
        return ""
    if any(given.get(kind) for kind in ("http", "https", "all")):
        return _chosen(given, scheme)
    if system := _of_system():
        if _spared_by_system(host):
            return ""
        return _chosen(system, scheme)
    if not (desktop.there() or pac.script()):
        return ""
    at, answer = _asked.get(_name(url), (0.0, ""))
    return answer if at and time.monotonic() - at < _KEEP_S else None


def ask(url: str) -> str:
    """Ask the script or the desktop for the proxy to ``url``; blocks."""
    parts = urlsplit(url)
    if script := pac.script():
        answer = usable(pac.answer(script, url))
    else:
        found = desktop.settings()
        free = spared(parts.hostname or "", parts.port, found.get("no", ""))
        scheme = _SCHEMES.get(parts.scheme, parts.scheme)
        answer = "" if free else _chosen(found, scheme)
    _asked[_name(url)] = (time.monotonic(), answer)
    return answer


def _name(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def _of_system() -> dict[str, str]:
    if sys.platform == "win32":
        return urllib.request.getproxies_registry()
    if sys.platform == "darwin":
        return urllib.request.getproxies_macosx_sysconf()
    return {}


def _spared_by_system(host: str) -> bool:
    if sys.platform == "win32":
        return bool(urllib.request.proxy_bypass_registry(host))
    return bool(urllib.request.proxy_bypass_macosx_sysconf(host))


def _chosen(proxies: dict[str, str], scheme: str) -> str:
    return usable(proxies.get(scheme) or proxies.get("all") or "")


def usable(address: str) -> str:
    """``address`` in the form that clients take."""
    if not address:
        return ""
    if "://" not in address:
        return f"http://{address}"
    kind, _, rest = address.partition("://")
    return f"socks5h://{rest}" if kind.lower() in _SOCKS else address


def shown(proxy: str) -> str:
    """Host and port of ``proxy``, without the sign-in."""
    return proxy.rpartition("://")[2].rpartition("@")[2].strip("/")


def is_here(host: str) -> bool:
    """Whether ``host`` is this computer, which no proxy leads to."""
    if host == "localhost" or host.endswith(".localhost"):
        return True
    address = _ip(host)
    return address is not None and (address.is_loopback or address.is_unspecified)


def spared(host: str, port: int | None, names: str) -> bool:
    """Whether ``names``, as in ``NO_PROXY``, exempt ``host``.

    A name counts for everything below it; networks as ``10.0.0.0/8`` are known.
    """
    host = host.lower()
    for name in names.replace(",", " ").lower().split():
        if name == "*" or name == f"{host}:{port}":
            return True
        if "/" in name and _in_network(host, name):
            return True
        name = name.lstrip("*").lstrip(".")
        if name and (host == name.strip("[]") or host.endswith(f".{name}")):
            return True
    return False


def _in_network(host: str, network: str) -> bool:
    address = _ip(host)
    try:
        return address is not None and address in ipaddress.ip_network(network, False)
    except ValueError:
        return False


def _ip(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


__all__ = [
    "SOMEWHERE",
    "ask",
    "is_here",
    "known_proxy",
    "proxy_for",
    "shown",
    "spared",
    "usable",
]
