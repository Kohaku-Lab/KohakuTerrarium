"""A tunnel while its program runs: its address, its connections, its end."""

import asyncio
from collections.abc import Callable

from kohakuterrarium.hosting.tunnel.process import TunnelProcess
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_START_SECONDS = 60


class TunnelError(Exception):
    """The program ended or gave no address; ``shown`` is a code to look up."""

    def __init__(self, reason: str, detail: str = "", shown: str = "") -> None:
        super().__init__(detail or reason)
        self.reason = reason
        self.shown = shown


class Reader:
    """Understands what one tunnel program prints."""

    def __init__(self) -> None:
        self.address: str | None = None
        self._last_line = ""

    def read(self, line: str) -> bool | None:
        """Take in a line; whether the program is connected now, when the line says it."""
        self._last_line = self.without_secrets(line) or self._last_line
        logger.debug("tunnel program", line=self._last_line)
        return self._connected(line)

    def without_secrets(self, line: str) -> str:
        """The line as it may be written to a log."""
        return line

    def _connected(self, line: str) -> bool | None:
        raise NotImplementedError

    def problem(self) -> TunnelError:
        """Why there is no tunnel, from what was printed last."""
        return TunnelError(
            "tunnel_failed", self._last_line or "the tunnel program gave no address"
        )


class Tunnel:
    """One running tunnel program.

    ``on_connected`` is told every time the program says, after its first connection,
    whether it is connected.
    """

    def __init__(
        self, command: list[str], reader: Reader, on_connected: Callable[[bool], None]
    ) -> None:
        self._reader = reader
        self._on_connected = on_connected
        self._ready = asyncio.Event()
        self._process = TunnelProcess(command, self._read)

    async def address(self) -> str:
        """The public address, once the program is connected."""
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
            raise self._reader.problem()
        return self._reader.address

    async def wait_ended(self) -> None:
        await self._process.wait_ended()

    async def stop(self) -> None:
        await self._process.stop()

    def _read(self, line: str) -> None:
        connected = self._reader.read(line)
        if connected is None or self._reader.address is None:
            return
        if self._ready.is_set():
            self._on_connected(connected)
        elif connected:
            self._ready.set()


__all__ = ["Reader", "Tunnel", "TunnelError"]
