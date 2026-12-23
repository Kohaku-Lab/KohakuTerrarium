"""A temporary public address from Cloudflare. Experimental: Cloudflare promises nothing."""

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from kohakuterrarium.api.remote_access.entrance.listener import Listener
from kohakuterrarium.api.remote_access.ways.base import Line, WayError
from kohakuterrarium.api.remote_access.ways.download import ProgramDownload
from kohakuterrarium.serving.tunnel.cloudflared.program import (
    CloudflaredProgram,
    ProgramError,
)
from kohakuterrarium.serving.tunnel.cloudflared.quick import (
    QuickTunnel,
    TunnelError,
    quick_command,
)

_NAME_SERVICE = "https://1.1.1.1/dns-query"
_NAME_SECONDS = 20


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


class _QuickLine(Line):
    def __init__(self, origin: str, tunnel: QuickTunnel) -> None:
        super().__init__(origin, origin)
        self._tunnel = tunnel
        self._watcher = asyncio.create_task(self._watch())

    async def _watch(self) -> None:
        # A program that is started again would get another address.
        await self._tunnel.wait_ended()
        self.end("tunnel_ended")

    async def close(self) -> None:
        await self._tunnel.stop()
        await self._watcher


class CloudflareQuickWay:
    """Reach KT from anywhere through an address that lasts until it is closed."""

    id = "cloudflare_quick"
    experimental = True
    temporary = True

    def __init__(
        self,
        folder: Path,
        program: CloudflaredProgram | None = None,
        name_known: Callable[[str], Awaitable[None]] = wait_for_name,
        command: Callable[[Path, int, Path], list[str]] = quick_command,
    ) -> None:
        self.program = program or CloudflaredProgram(folder / "programs")
        self.download = ProgramDownload(self.program)
        self._config = folder / "cloudflared-quick.json"
        self._name_known = name_known
        self._command = command

    def missing(self) -> str | None:
        if self.program.present:
            return None
        return "program_missing" if self.program.available else "not_supported"

    def listen_at(self) -> tuple[str, int]:
        return "127.0.0.1", 0

    async def connect(self, listener: Listener) -> Line:
        line: _QuickLine | None = None

        def connected_again() -> None:
            if line is not None:
                line.changed.set()

        try:
            program = await asyncio.to_thread(self.program.path)
        except ProgramError as exc:
            raise WayError(exc.reason, str(exc)) from exc
        command = self._command(program, listener.port, self._config)
        tunnel = QuickTunnel(command, connected_again)
        try:
            origin = await tunnel.address()
            await self._name_known(urlsplit(origin).hostname or "")
        except BaseException as exc:
            await tunnel.stop()
            if isinstance(exc, TunnelError):
                raise WayError("tunnel_failed", str(exc)) from exc
            raise
        line = _QuickLine(origin, tunnel)
        return line


__all__ = ["CloudflareQuickWay", "wait_for_name"]
