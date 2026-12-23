"""A temporary public address from Cloudflare, without an account."""

import asyncio
import re
from collections.abc import Callable
from pathlib import Path

from kohakuterrarium.mcp_server.records import write_json
from kohakuterrarium.serving.tunnel.process import TunnelProcess

_ADDRESS = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com(?![\w./-])")
_CONNECTED = "Registered tunnel connection"
_START_SECONDS = 60


class TunnelError(Exception):
    """The tunnel program ended or gave no address."""


def quick_command(program: Path, port: int, config: Path) -> list[str]:
    """Lead a new temporary address to ``port`` and to nothing else.

    The empty config keeps a file in the user's own ``.cloudflared`` folder out of it.
    """
    write_json(config, {})
    return [
        str(program),
        "tunnel",
        "--no-autoupdate",
        "--config",
        str(config),
        "--metrics",
        "127.0.0.1:0",
        "--grace-period",
        "1s",
        "--url",
        f"http://127.0.0.1:{port}",
    ]


class QuickTunnel:
    """One temporary address while its program runs.

    ``on_connected`` is called for every connection to Cloudflare after the first.
    """

    def __init__(self, command: list[str], on_connected: Callable[[], None]) -> None:
        self._on_connected = on_connected
        self._address: str | None = None
        self._ready = asyncio.Event()
        self._last_line = ""
        self._process = TunnelProcess(command, self._read)

    async def address(self) -> str:
        """The address, once the program is connected."""
        ready = asyncio.create_task(self._ready.wait())
        ended = asyncio.create_task(self._process.wait_ended())
        try:
            await asyncio.wait(
                {ready, ended},
                timeout=_START_SECONDS,
                return_when=asyncio.FIRST_COMPLETED,
            )
        finally:
            ready.cancel()
            ended.cancel()
        if not self._ready.is_set() or not self._process.running:
            raise TunnelError(self._last_line or "the tunnel program gave no address")
        return self._address

    async def wait_ended(self) -> None:
        await self._process.wait_ended()

    async def stop(self) -> None:
        await self._process.stop()

    def _read(self, line: str) -> None:
        self._last_line = line or self._last_line
        if self._address is None:
            found = _ADDRESS.search(line)
            self._address = found.group() if found else None
        elif _CONNECTED in line:
            if self._ready.is_set():
                self._on_connected()
            self._ready.set()


__all__ = ["QuickTunnel", "TunnelError", "quick_command"]
