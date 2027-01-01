"""A uvicorn server that sleeps while nothing happens, and keeps connections that rest."""

import asyncio
import socket

import uvicorn

from kohakuterrarium.utils.network.listening import keep_listening
from kohakuterrarium.utils.timing.together import until_next

# So long a connection without a request stays open: longer than a tunnel or proxy before
# KT keeps one for its next request (Caddy 120 s, cloudflared and Traefik 90 s, nginx 60 s).
IDLE_SECONDS = 150
# How often the Date header is made anew.
_TICK_SECONDS = 1.0
# Uvicorn does its work of a second on every tenth tick.
_TICKS_A_SECOND = 10


class QuietServer(uvicorn.Server):
    """Wakes once a second, and at once when ``should_exit`` is set by any thread."""

    _ends = False
    _loop: asyncio.AbstractEventLoop | None = None
    _woken: asyncio.Event | None = None

    def __init__(self, config: uvicorn.Config) -> None:
        config.timeout_keep_alive = IDLE_SECONDS
        super().__init__(config)

    @property
    def should_exit(self) -> bool:
        return self._ends

    @should_exit.setter
    def should_exit(self, ends: bool) -> None:
        self._ends = ends
        loop, woken = self._loop, self._woken
        if not ends or loop is None or woken is None:
            return
        try:
            loop.call_soon_threadsafe(woken.set)
        except RuntimeError:
            # The loop has closed, so the server has ended already.
            pass

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        keep_listening()
        await super().startup(sockets=sockets)

    async def main_loop(self) -> None:
        self._woken = asyncio.Event()
        self._loop = asyncio.get_running_loop()
        count = 0
        while not await self.on_tick(count):
            count += _TICKS_A_SECOND
            try:
                await asyncio.wait_for(self._woken.wait(), until_next(_TICK_SECONDS))
            except asyncio.TimeoutError:
                pass


__all__ = ["IDLE_SECONDS", "QuietServer"]
