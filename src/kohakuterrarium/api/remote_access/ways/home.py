"""The home network: the entrance answers at this computer's own address."""

import asyncio
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING

from kohakuterrarium.api.remote_access.ways.base import Line, WayError
from kohakuterrarium.hosting.records import read_json, write_json
from kohakuterrarium.utils.network.lan_address import is_own_address, lan_address

if TYPE_CHECKING:
    from kohakuterrarium.api.remote_access.entrance.listener import Listener

FIRST_PORT = 8031
LOOK_SECONDS = 30
PLACE = "home"


class _HomeLine(Line):
    def __init__(self, origin: str, watching: Callable[[], bool]) -> None:
        super().__init__(origin, PLACE)
        self._watcher = asyncio.create_task(self._watch(watching))

    async def _watch(self, still_there: Callable[[], bool]) -> None:
        while still_there():
            await asyncio.sleep(LOOK_SECONDS)
        self.end("network_changed")

    async def close(self) -> None:
        self._watcher.cancel()
        with suppress(asyncio.CancelledError):
            await self._watcher


class HomeWay:
    """Reach KT from devices on the same network, without any tunnel."""

    id = "home"
    # A sign-in needs https, which the home network does not have.
    serves = ("devices",)
    experimental = False
    temporary = False
    reopens = True
    download = None
    setup = None

    def __init__(
        self,
        folder: Path,
        find_address: Callable[[], str | None] = lan_address,
        is_ours: Callable[[str], bool] = is_own_address,
    ) -> None:
        self._port_file = folder / "home.json"
        self._find_address = find_address
        self._is_ours = is_ours

    def missing(self) -> str | None:
        return None if self._find_address() else "no_network"

    def guest(self) -> None:
        return None

    def listen_at(self) -> tuple[str, int] | tuple[str, int, int]:
        address = self._find_address()
        if address is None:
            raise WayError("no_network")
        try:
            ports = self._known_ports()
        except OSError:
            ports = []
        return address, *(ports or [FIRST_PORT])

    def _known_ports(self) -> list[int]:
        """The port of this KT, then the one it took while another program had that."""
        try:
            kept = read_json(self._port_file)
            ports = [int(kept["port"]), int(kept.get("spare", 0))]
        except (FileNotFoundError, ValueError, KeyError, TypeError, AttributeError):
            return []
        return ports if ports[1] else ports[:1]

    def _keep_port(self, port: int) -> None:
        """Have the next start use the same address, which the devices know."""
        with suppress(OSError):
            known = self._known_ports()
            if port not in known:
                own = known[0] if known else 0
                kept = {"port": own, "spare": port} if own else {"port": port}
                write_json(self._port_file, kept)

    async def connect(self, listener: "Listener") -> Line:
        if not listener.beside:
            await asyncio.to_thread(self._keep_port, listener.port)
        host = f"[{listener.host}]" if ":" in listener.host else listener.host
        return _HomeLine(
            f"http://{host}:{listener.port}",
            lambda: self._is_ours(listener.host),
        )


__all__ = ["HomeWay"]
