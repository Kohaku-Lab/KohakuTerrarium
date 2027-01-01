"""The socket of the entrance: its own port, never the one KT serves on."""

import asyncio
import os
import socket
from collections.abc import Generator
from contextlib import contextmanager

import uvicorn
from starlette.types import ASGIApp

from kohakuterrarium.hosting.page_socket import PageSocket
from kohakuterrarium.hosting.quiet_server import QuietServer
from kohakuterrarium.laboratory._internal.transport.ws import LAB_WS_MAX_SIZE
from kohakuterrarium.utils.network.host_api import announce, withdraw

_START_SECONDS = 10
_DRAIN_SECONDS = 2
_LOOK_SECONDS = 0.1


class _Server(QuietServer):
    """A second server in the process; the first one keeps the signal handlers."""

    @contextmanager
    def capture_signals(self) -> Generator[None, None, None]:
        yield


async def until_free(host: str, port: int, seconds: float) -> None:
    """Give a program that is about to end up to ``seconds`` to leave ``port``."""
    until = asyncio.get_running_loop().time() + seconds
    while asyncio.get_running_loop().time() < until:
        try:
            _bind(host, port, or_any=False).close()
        except OSError:
            await asyncio.sleep(_LOOK_SECONDS)
        else:
            return


def _bind(host: str, *ports: int, or_any: bool = True) -> socket.socket:
    """A listening socket on the first of ``ports`` that is free, or else on any one."""
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    candidates = list(dict.fromkeys((*ports, 0) if or_any else ports))
    for candidate in candidates:
        sock = socket.socket(family, socket.SOCK_STREAM)
        if os.name == "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, candidate))
            # Two programs may bind a port that nobody listens on; only one can listen.
            sock.listen()
        except OSError:
            sock.close()
            if candidate == candidates[-1]:
                raise
        else:
            return sock
    raise AssertionError("unreachable")


class Listener:
    """Serves an entrance on one address until it is stopped or fails.

    ``beside`` says that another server has the known port, which stays the known one.
    """

    def __init__(
        self, app: ASGIApp, host: str, *ports: int, beside: bool = False
    ) -> None:
        self.beside = beside
        self._socket = _bind(host, *ports)
        self.host = host
        self.port: int = self._socket.getsockname()[1]
        self._server = _Server(
            uvicorn.Config(
                app,
                lifespan="off",
                access_log=False,
                log_config=None,
                proxy_headers=False,
                server_header=False,
                ws=PageSocket,
                # The machines of a laboratory send whole sessions.
                ws_max_size=LAB_WS_MAX_SIZE,
                timeout_graceful_shutdown=_DRAIN_SECONDS,
            )
        )
        self._serving: asyncio.Task[None] | None = None

    async def start(self) -> None:
        """Serve; returns once requests are answered."""
        self._serving = asyncio.create_task(self._server.serve([self._socket]))
        deadline = asyncio.get_running_loop().time() + _START_SECONDS
        while not self._server.started:
            if self._serving.done() or asyncio.get_running_loop().time() > deadline:
                await self.stop()
                raise RuntimeError("the entrance did not start")
            await asyncio.sleep(0.01)
        announce(self.port)

    @property
    def running(self) -> bool:
        return self._serving is not None and not self._serving.done()

    async def wait_stopped(self) -> None:
        """Return when nobody answers at the entrance any more."""
        if self._serving is not None:
            await asyncio.wait({self._serving})

    async def stop(self) -> None:
        """Close the port and everything open through it."""
        self._server.should_exit = True
        if self._serving is not None:
            await asyncio.gather(self._serving, return_exceptions=True)
        self._socket.close()
        withdraw(self.port)


__all__ = ["Listener"]
