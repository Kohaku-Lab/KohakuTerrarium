"""Tell the names of the user's own Tailscale network from public websites under them.

Tailscale gives both ``<computer>.<network>.ts.net``. Inside a network such a name leads to
an address of Tailscale; a Funnel website of somebody else leads to one of the internet.
"""

import asyncio
import time
from ipaddress import ip_address, ip_network

TAILNET = ".ts.net"
_NETWORKS = (ip_network("100.64.0.0/10"), ip_network("fd7a:115c:a1e0::/48"))
_KNOWN_SECONDS = 300
_MOST_NAMES = 64
_WAIT_SECONDS = 3.0


class TailnetNames:
    """Which names lie in the Tailscale network of this computer."""

    def __init__(self) -> None:
        self._known: dict[str, tuple[bool, float]] = {}

    async def has(self, name: str) -> bool:
        """Whether ``name`` leads to a computer of the own network."""
        if not name.endswith(TAILNET):
            return False
        own, until = self._known.get(name, (False, 0.0))
        if time.monotonic() >= until:
            own = await _leads_inside(name)
            if len(self._known) >= _MOST_NAMES:
                self._known.clear()
            self._known[name] = own, time.monotonic() + _KNOWN_SECONDS
        return own


async def _leads_inside(name: str) -> bool:
    asking = asyncio.get_running_loop().getaddrinfo(name, None)
    try:
        found = await asyncio.wait_for(asking, _WAIT_SECONDS)
    except (OSError, UnicodeError, asyncio.TimeoutError):
        return False
    addresses = {ip_address(answer[4][0].partition("%")[0]) for answer in found}
    return bool(addresses) and all(
        any(address in network for network in _NETWORKS) for address in addresses
    )


__all__ = ["TAILNET", "TailnetNames"]
