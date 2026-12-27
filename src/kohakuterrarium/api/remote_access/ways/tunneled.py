"""What all ways through a tunnel program share."""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from urllib.parse import urlsplit

from kohakuterrarium.api.remote_access.entrance.listener import Listener
from kohakuterrarium.api.remote_access.ways.base import Line, WayError
from kohakuterrarium.errors import error_text
from kohakuterrarium.hosting.tunnel.names import wait_for_name
from kohakuterrarium.hosting.tunnel.running import Reader, Tunnel, TunnelError

# A connection that is back sooner was not lost.
_SETTLE_SECONDS = 3


class _TunnelLine(Line):
    def __init__(self, origin: str, tunnel: Tunnel) -> None:
        super().__init__(origin, origin)
        self._tunnel = tunnel
        self._losing: asyncio.TimerHandle | None = None
        self._watcher = asyncio.create_task(self._watch())

    def tell(self, connected: bool) -> None:
        """Take in what the program says of its connection."""
        if connected:
            self._stop_losing()
            self._turn(True)
        elif self.is_connected and self._losing is None:
            loop = asyncio.get_running_loop()
            self._losing = loop.call_later(_SETTLE_SECONDS, self._lose)

    def heard(self) -> None:
        self.tell(True)

    def _lose(self) -> None:
        self._losing = None
        self._turn(False)

    def _stop_losing(self) -> None:
        if self._losing is not None:
            self._losing.cancel()
            self._losing = None

    def _turn(self, connected: bool) -> None:
        if connected != self.is_connected:
            self.is_connected = connected
            self.changed.set()

    async def _watch(self) -> None:
        await self._tunnel.wait_ended()
        self.end("tunnel_ended")

    async def close(self) -> None:
        self._stop_losing()
        await self._tunnel.stop()
        await self._watcher


class TunneledWay:
    """A way whose address a tunnel program leads to the entrance."""

    id: str
    serves = ("devices", "agents")
    experimental = False
    temporary = False
    reopens = True
    download = None
    setup = None

    def __init__(
        self, name_known: Callable[[str], Awaitable[None]] = wait_for_name
    ) -> None:
        self._name_known = name_known

    def missing(self) -> str | None:
        raise NotImplementedError

    def program(self) -> Path:
        """The program to start; raises when it is not there or not the right one."""
        raise NotImplementedError

    def command(self, program: Path, port: int) -> list[str]:
        """How to start the program so that it leads to ``port``."""
        raise NotImplementedError

    def reader(self) -> Reader:
        raise NotImplementedError

    def opened(self, origin: str) -> None:
        """Note the address the program gave."""

    def guest(self) -> None:
        return None

    def listen_at(self) -> tuple[str, int]:
        return "127.0.0.1", 0

    async def connect(self, listener: Listener) -> Line:
        line: _TunnelLine | None = None
        connected = True

        def tell(now: bool) -> None:
            nonlocal connected
            connected = now
            if line is not None:
                line.tell(now)

        program = await asyncio.to_thread(self.program)
        command = await asyncio.to_thread(self.command, program, listener.port)
        tunnel = Tunnel(command, self.reader(), tell)
        try:
            origin = await tunnel.address()
            await self._name_known(urlsplit(origin).hostname or "")
            await asyncio.to_thread(self.opened, origin)
        except BaseException as exc:
            await tunnel.stop()
            if isinstance(exc, TunnelError):
                raise WayError(exc.reason, error_text(exc), exc.shown) from exc
            raise
        line = _TunnelLine(origin, tunnel)
        line.tell(connected)
        return line


__all__ = ["TunneledWay", "wait_for_name"]
