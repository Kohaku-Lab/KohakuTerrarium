"""One address of this computer where the workers of several hosts connect."""

import asyncio
from collections.abc import Awaitable, Callable

from kohakuterrarium.laboratory._internal.handshake import (
    NotYetError,
    put_off,
    read_hello,
    refuse_token,
)
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.protocol import HelloPayload
from kohakuterrarium.laboratory._internal.transport.base import (
    Connection,
    Server,
    Transport,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# From the token a worker shows to the running host it belongs to, or None.
FindHost = Callable[[str], Awaitable[HostEngine | None]]


class Door:
    """Listens for workers and hands each to the host its token belongs to."""

    WHAT = "workers"

    def __init__(self, transport: Transport, find_host: FindHost) -> None:
        self._transport = transport
        self._find_host = find_host
        self._server: Server | None = None
        self._accepting: asyncio.Task | None = None
        self._greeting: set[asyncio.Task] = set()

    @property
    def server(self) -> Server | None:
        """What listens, while the door is open."""
        return self._server

    @property
    def is_open(self) -> bool:
        return self._server is not None

    async def open(self, bind_host: str, bind_port: int) -> None:
        """Listen at an address; raises when it is taken."""
        self._server = await self._transport.serve(f"{bind_host}:{bind_port}")
        self._accepting = asyncio.create_task(self._accept(self._server))
        logger.info("listening", door=self.WHAT, address=f"{bind_host}:{bind_port}")

    async def close(self) -> None:
        """Stop listening, and part from the workers that came through."""
        server, self._server = self._server, None
        if server is None:
            return
        await server.close()
        await self._accepting
        for task in self._greeting:
            task.cancel()
        await asyncio.gather(*self._greeting, return_exceptions=True)

    async def _accept(self, server: Server) -> None:
        try:
            async for conn in server.connections():
                task = asyncio.create_task(self._greet(conn))
                self._greeting.add(task)
                task.add_done_callback(self._greeting.discard)
        except Exception:
            logger.exception("no more workers can connect")

    async def _let_in(
        self, host: HostEngine, conn: Connection, hello: HelloPayload
    ) -> None:
        await host.accept(conn, hello)

    async def _greet(self, conn: Connection) -> None:
        try:
            hello = await read_hello(conn)
            if hello is None:
                return
            try:
                host = await self._find_host(hello.token)
            except NotYetError as why:
                await put_off(conn, hello, why)
                return
            if host is None:
                await refuse_token(conn, hello)
            else:
                await self._let_in(host, conn, hello)
        except BaseException as exc:
            await conn.close()
            if not isinstance(exc, Exception):
                raise
            logger.exception("a worker could not connect")


class NodeDoor(Door):
    """The door for the node processes that this server started."""

    WHAT = "own node process"

    async def _let_in(
        self, host: HostEngine, conn: Connection, hello: HelloPayload
    ) -> None:
        await host.accept_own_node(conn, hello)


__all__ = ["Door", "FindHost", "NodeDoor"]
