"""The open connections of each account, so that they end when its rights change, and
those of one login when somebody signs out.

A socket is checked when it opens. One that ends here looks to its endpoint like a
client that left, and to the client like a server to connect to again. Before the
endpoint accepted it, that is a ``WebSocketDisconnect`` instead of a message. A request
that waits for something runs in :meth:`_Socket.unless_ended`.
"""

import asyncio
import threading
from collections.abc import Coroutine, Iterator
from contextlib import contextmanager, suppress
from typing import Any

from starlette.types import Message, Receive, Send
from starlette.websockets import WebSocketDisconnect

from kohakuterrarium.utils.async_utils import end_tasks

# "Service restart": clients connect again.
CLOSE_CODE = 1012


class RightsChangedError(Exception):
    """The rights of the account changed while its request was waiting."""


class _Socket:
    def __init__(self, login: str = "") -> None:
        self.login = login
        self._loop = asyncio.get_running_loop()
        self._ended = asyncio.Event()

    def end(self) -> None:
        """Safe from any thread."""
        try:
            self._loop.call_soon_threadsafe(self._ended.set)
        except RuntimeError:
            # The loop is closed, and the socket with it.
            return

    async def unless_ended(self, work: Coroutine[Any, Any, Any]) -> Any:
        """The result of ``work``; it is cancelled when the connection is ended."""
        task = asyncio.ensure_future(work)
        ended = asyncio.ensure_future(self._ended.wait())
        try:
            await asyncio.wait({task, ended}, return_when=asyncio.FIRST_COMPLETED)
            if self._ended.is_set():
                raise RightsChangedError
            return task.result()
        finally:
            await end_tasks(task, ended)

    def wrap(self, receive: Receive, send: Send) -> tuple[Receive, Send]:
        """Both directions of the socket; each closes it once the socket was ended."""
        closed = accepted = False

        async def close() -> None:
            nonlocal closed
            if not closed:
                closed = True
                # The client may have left by itself.
                with suppress(OSError):
                    await send({"type": "websocket.close", "code": CLOSE_CODE})
            if not accepted:
                raise WebSocketDisconnect(CLOSE_CODE)

        async def received() -> Message:
            message = asyncio.ensure_future(receive())
            ended = asyncio.ensure_future(self._ended.wait())
            try:
                await asyncio.wait(
                    {message, ended}, return_when=asyncio.FIRST_COMPLETED
                )
                if not self._ended.is_set():
                    return message.result()
            finally:
                message.cancel()
                ended.cancel()
            await close()
            return {"type": "websocket.disconnect", "code": CLOSE_CODE}

        async def sent(message: Message) -> None:
            nonlocal accepted
            if not self._ended.is_set():
                accepted = accepted or message["type"] == "websocket.accept"
                await send(message)
                return
            await close()
            # What a server raises for a client that has left.
            raise OSError("the socket was ended")

        return received, sent


class OpenSockets:
    """The sockets and waiting requests of one application."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._open: dict[int | None, set[_Socket]] = {}

    @contextmanager
    def of(self, user_id: int | None, login: str = "") -> Iterator[_Socket]:
        """Count a new connection of ``user_id``, or of nobody, as open while inside.

        ``login`` names the login of the account that opened it.
        """
        socket = _Socket(login)
        with self._lock:
            self._open.setdefault(user_id, set()).add(socket)
        try:
            yield socket
        finally:
            with self._lock:
                left = self._open[user_id]
                left.discard(socket)
                if not left:
                    del self._open[user_id]

    def end(self, user_id: int, *, but: str = "") -> None:
        """End every open connection of ``user_id``, except those of the login ``but``."""
        with self._lock:
            sockets = list(self._open.get(user_id, ()))
        for socket in sockets:
            if not but or socket.login != but:
                socket.end()

    def end_login(self, login: str) -> None:
        """End every open connection that the login ``login`` has."""
        for socket in self._all():
            if socket.login == login:
                socket.end()

    def end_all(self) -> None:
        """End every open connection."""
        for socket in self._all():
            socket.end()

    def _all(self) -> list[_Socket]:
        with self._lock:
            return [socket for group in self._open.values() for socket in group]


_creating = threading.Lock()


def open_sockets(app: Any) -> OpenSockets:
    """The open sockets of ``app``."""
    with _creating:
        found = getattr(app.state, "open_sockets", None)
        if found is None:
            found = app.state.open_sockets = OpenSockets()
        return found


__all__ = ["CLOSE_CODE", "OpenSockets", "RightsChangedError", "open_sockets"]
