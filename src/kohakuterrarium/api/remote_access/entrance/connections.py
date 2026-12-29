"""The requests and sockets that paired devices, and agents outside KT, have open now."""

import asyncio
from collections import Counter
from collections.abc import Callable, Collection

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Close code of a socket whose device was removed; the page then asks to pair again.
DEVICE_REMOVED = 4401
# The entrance closes: it opens again by itself, or only when somebody opens it.
ENTRANCE_CLOSED = 1001
ADDRESS_CLOSED = 4410
# How long a handler may take to notice that its connection was ended.
_LEAVE_SECONDS = 0.5
# How soon a device that another server has removed loses what it has open here.
LOOK_SECONDS = 3.0


class _Connection:
    """One request or socket, which can be ended from outside of its handler."""

    def __init__(self, scope: Scope, receive: Receive, send: Send, at: str) -> None:
        # The address it came in by.
        self.at = at
        self._kind = scope["type"]
        self._receive = receive
        self._send = send
        self._ended = asyncio.Event()
        self._code = DEVICE_REMOVED
        self._handler = asyncio.current_task()
        self._cut: asyncio.TimerHandle | None = None

    @property
    def ended(self) -> bool:
        return self._ended.is_set()

    async def receive(self) -> Message:
        """The next message, or a disconnect as soon as the connection is ended."""
        if self._ended.is_set():
            return self._disconnect()
        incoming = asyncio.ensure_future(self._receive())
        ended = asyncio.ensure_future(self._ended.wait())
        try:
            await asyncio.wait({incoming, ended}, return_when=asyncio.FIRST_COMPLETED)
            return self._disconnect() if self._ended.is_set() else incoming.result()
        finally:
            ended.cancel()
            incoming.cancel()

    async def send(self, message: Message) -> None:
        if self._ended.is_set():
            raise OSError("this connection was ended")
        await self._send(message)

    async def end(self, code: int) -> None:
        if self._ended.is_set():
            return
        self._code = code
        self._ended.set()
        # Some handlers wait for news only and never look at their socket.
        loop = asyncio.get_running_loop()
        self._cut = loop.call_later(_LEAVE_SECONDS, self._handler.cancel)
        if self._kind == "websocket":
            try:
                await self._send({"type": "websocket.close", "code": code})
            except (OSError, RuntimeError):
                pass  # The client left first.

    def left(self) -> None:
        """Note that the handler is done."""
        if self._cut is not None:
            self._cut.cancel()

    def _disconnect(self) -> Message:
        if self._kind == "websocket":
            return {"type": "websocket.disconnect", "code": self._code}
        return {"type": "http.disconnect"}


class Connections:
    """Open connections by device, so that removing a device ends them.

    ``allowed`` reads the ids of all devices (blocking): another server of the same
    config folder may remove one too.
    """

    def __init__(
        self,
        changed: Callable[[], None],
        allowed: Callable[[], Collection[str]] | None = None,
        *,
        look: float = LOOK_SECONDS,
    ) -> None:
        self._changed = changed
        self._allowed = allowed
        self._look = look
        self._looking: asyncio.Task[None] | None = None
        # Those of agents, which are no devices, are under None.
        self._open: dict[str | None, set[_Connection]] = {}
        self._sockets: Counter[str] = Counter()

    @property
    def connected(self) -> set[str]:
        """The devices that have a page open: one that holds a socket."""
        return {device for device, count in self._sockets.items() if count > 0}

    async def run(
        self,
        device_id: str | None,
        app: ASGIApp,
        scope: Scope,
        receive: Receive,
        send: Send,
        at: str = "",
    ) -> None:
        """Hand one request or socket of a device, come in by ``at``, to ``app``; no
        ``device_id`` is one of an agent, which has no sockets."""
        connection = _Connection(scope, receive, send, at)
        self._open.setdefault(device_id, set()).add(connection)
        if self._looking is None and self._allowed is not None:
            self._looking = asyncio.create_task(self._end_removed())
        is_socket = scope["type"] == "websocket"
        if is_socket:
            self._count(device_id, 1)
        try:
            await app(scope, connection.receive, connection.send)
        except (Exception, asyncio.CancelledError):
            # What a handler says about a connection that was cut is no error.
            if not connection.ended:
                raise
        finally:
            connection.left()
            mine = self._open.get(device_id, set())
            mine.discard(connection)
            if not mine:
                self._open.pop(device_id, None)
            if is_socket:
                self._count(device_id, -1)

    async def _end_removed(self) -> None:
        """End what devices have open that are not allowed any more."""
        while self._open:
            await asyncio.sleep(self._look)
            # One that is allowed from now on is not in the list that is read now.
            here = set(self._open) - {None}
            try:
                allowed = await run_in_io_executor(self._allowed)
            except Exception as exc:
                logger.warning("The allowed devices are not read", error=str(exc))
                continue
            for device_id in here.difference(allowed):
                await self.end(device_id)
        self._looking = None

    async def end(self, device_id: str) -> None:
        """End everything a device has open."""
        found = list(self._open.get(device_id, ()))
        await asyncio.gather(*(one.end(DEVICE_REMOVED) for one in found))

    async def end_all(self, code: int, at: str | None) -> bool:
        """End everything that came in by the address ``at``, which closes. False when
        nothing did."""
        every = [one for device in self._open.values() for one in device]
        found = [one for one in every if one.at == at]
        await asyncio.gather(*(one.end(code) for one in found))
        return bool(found)

    def _count(self, device_id: str, step: int) -> None:
        before = self._sockets[device_id]
        self._sockets[device_id] += step
        if self._sockets[device_id] <= 0:
            del self._sockets[device_id]
        if 0 in (before, before + step):
            self._changed()


__all__ = ["ADDRESS_CLOSED", "Connections", "DEVICE_REMOVED", "ENTRANCE_CLOSED"]
