"""OpenAI's own tunnel: ChatGPT reaches the tools here, and there is no public address."""

import asyncio
import os
from collections.abc import Awaitable, Callable
from pathlib import Path

from kohakuterrarium.api.remote_access.agents.paths import MCP_PATH
from kohakuterrarium.api.remote_access.entrance.listener import Listener
from kohakuterrarium.api.remote_access.ways.base import Line, WayError
from kohakuterrarium.api.remote_access.ways.setup.openai import OpenAISetup
from kohakuterrarium.mcp_server.records import SECRET_HEADER
from kohakuterrarium.serving.tunnel.installed import installed_program
from kohakuterrarium.serving.tunnel.openai.client import (
    ANSWER_SECONDS,
    PROXIES,
    REFUSALS,
    SILENT,
    ClientState,
    probe_client,
    run_command,
    run_environment,
)
from kohakuterrarium.serving.tunnel.process import TunnelProcess
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

PROGRAM = "tunnel-client"
_LOOK_SECONDS = 1
_LATER_SECONDS = 15

Probe = Callable[[Path], Awaitable[ClientState]]


class _OpenAILine(Line):
    """The running program; it says itself whether OpenAI answers it."""

    def __init__(
        self, port: int, tunnel_id: str, process: TunnelProcess, probe: Callable
    ) -> None:
        super().__init__(f"http://127.0.0.1:{port}", tunnel_id)
        self._process = process
        self._probe = probe
        self._ready = True
        self._watchers = [
            asyncio.create_task(self._watch_end()),
            asyncio.create_task(self._watch_answers()),
        ]

    async def _watch_end(self) -> None:
        await self._process.wait_ended()
        self.end("tunnel_ended")

    async def _watch_answers(self) -> None:
        while True:
            await asyncio.sleep(_LATER_SECONDS)
            state = await self._probe()
            if state.ready != self._ready:
                self._ready = state.ready
                self.changed.set()

    async def is_reached(self) -> bool:
        self._ready = (await self._probe()).ready
        return self._ready

    async def close(self) -> None:
        await self._process.stop()
        for watcher in self._watchers:
            watcher.cancel()
        await asyncio.gather(*self._watchers, return_exceptions=True)


class OpenAIWay:
    """Reach the tools from ChatGPT through the tunnel of the user's OpenAI account."""

    id = "openai"
    serves = ("agents",)
    experimental = True
    temporary = False
    reopens = True
    download = None

    def __init__(
        self,
        folder: Path,
        find: Callable[[str], str | None] = installed_program,
        probe: Probe = probe_client,
    ) -> None:
        self._folder = folder / "openai"
        self.setup = OpenAISetup(self._folder)
        self._find = find
        self._probe = probe

    def missing(self) -> str | None:
        if self.setup.step():
            return "setup_needed"
        return None if self._program() else "tunnel_client_missing"

    def guest(self) -> tuple[str, str]:
        """Name and secret of the one agent that comes through this tunnel."""
        return "ChatGPT", self.setup.secret()

    def listen_at(self) -> tuple[str, int]:
        return "127.0.0.1", 0

    def _program(self) -> str | None:
        named = self.setup.program()
        if named:
            return named if Path(named).is_file() else None
        return self._find(PROGRAM)

    async def connect(self, listener: Listener) -> Line:
        program, tunnel_id = self._program(), self.setup.address()
        if program is None or tunnel_id is None:
            raise WayError("tunnel_client_missing")
        url_file = self._folder / "client-url"
        url_file.unlink(missing_ok=True)
        process = TunnelProcess(
            run_command(program, tunnel_id, str(self.setup.key_file), url_file),
            lambda line: logger.debug("tunnel-client", line=line),
            given=run_environment(
                {name: os.environ[name] for name in PROXIES if name in os.environ},
                f"http://127.0.0.1:{listener.port}{MCP_PATH}",
                (SECRET_HEADER, self.setup.secret()),
            ),
        )

        async def probe() -> ClientState:
            return await self._probe(url_file)

        try:
            await self._wait_until_answered(process, probe)
        except BaseException:
            await process.stop()
            raise
        return _OpenAILine(listener.port, tunnel_id, process, probe)

    async def _wait_until_answered(
        self, process: TunnelProcess, probe: Callable[[], Awaitable[ClientState]]
    ) -> None:
        clock = asyncio.get_running_loop().time
        until, said, silent = clock() + ANSWER_SECONDS, "", True
        while clock() < until:
            if not process.running:
                raise WayError("tunnel_ended", said)
            state = await probe()
            if state.ready:
                return
            said = state.said or said
            silent = silent and state.silent
            if state.status in REFUSALS:
                raise WayError("openai_refused", said, f"HTTP {state.status}")
            await asyncio.sleep(_LOOK_SECONDS)
        if silent:
            raise WayError("tunnel_client_silent", SILENT)
        raise WayError("openai_unreachable", said)


__all__ = ["OpenAIWay"]
