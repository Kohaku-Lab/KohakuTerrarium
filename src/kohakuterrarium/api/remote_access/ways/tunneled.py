"""What all ways through a tunnel program share."""

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
from pathlib import Path
from urllib.parse import urlsplit

from kohakuterrarium.api.remote_access.entrance.listener import Listener
from kohakuterrarium.api.remote_access.ways.base import Line, WayError
from kohakuterrarium.errors import error_text
from kohakuterrarium.serving.tunnel.running import Reader, Tunnel, TunnelError
from kohakuterrarium.utils.deferred import deferred_module

httpx = deferred_module("httpx")

_NAME_SERVICE = "https://1.1.1.1/dns-query"
_NAME_SECONDS = 20
# A program that connects several times in a row makes KT look once.
_SETTLE_SECONDS = 3


async def wait_for_name(name: str) -> None:
    """Wait until Cloudflare's own name service knows a new address.

    A system that asks too early keeps the answer "no such name" for minutes.
    """
    query = {"name": name, "type": "A"}
    accept = {"Accept": "application/dns-json"}
    deadline = asyncio.get_running_loop().time() + _NAME_SECONDS
    async with httpx.AsyncClient(timeout=5) as client:
        while asyncio.get_running_loop().time() < deadline:
            with suppress(httpx.HTTPError, ValueError, AttributeError):
                answer = await client.get(_NAME_SERVICE, params=query, headers=accept)
                if answer.json().get("Answer"):
                    return
            await asyncio.sleep(1)


class _TunnelLine(Line):
    def __init__(self, origin: str, tunnel: Tunnel) -> None:
        super().__init__(origin, origin)
        self._tunnel = tunnel
        self._watcher = asyncio.create_task(self._watch())

    async def _watch(self) -> None:
        await self._tunnel.wait_ended()
        self.end("tunnel_ended")

    async def close(self) -> None:
        await self._tunnel.stop()
        await self._watcher


class TunneledWay:
    """A way whose address a tunnel program leads to the entrance."""

    id: str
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

    def listen_at(self) -> tuple[str, int]:
        return "127.0.0.1", 0

    async def connect(self, listener: Listener) -> Line:
        line: Line | None = None
        loop = asyncio.get_running_loop()
        settling: asyncio.TimerHandle | None = None

        def connected_again() -> None:
            nonlocal settling
            if line is not None and (settling is None or settling.when() < loop.time()):
                settling = loop.call_later(_SETTLE_SECONDS, line.changed.set)

        program = await asyncio.to_thread(self.program)
        command = await asyncio.to_thread(self.command, program, listener.port)
        tunnel = Tunnel(command, self.reader(), connected_again)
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
        return line


__all__ = ["TunneledWay", "wait_for_name"]
