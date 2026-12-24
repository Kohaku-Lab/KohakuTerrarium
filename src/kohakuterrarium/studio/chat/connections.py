"""One connection per bot in this process, shared by everybody who uses the bot."""

import asyncio
from typing import Callable

from kohakuterrarium.modules.chat_app.base import (
    ChatApp,
    ChatEvent,
    ChatProblem,
    ChatRefused,
    Connected,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

FIRST_WAIT_S = 5.0
LONGEST_WAIT_S = 300.0
REFUSED_WAIT_S = 600.0
# Takes an event; what it returns is done when the event is stored.
Listener = Callable[[ChatEvent], asyncio.Future]


class Connection:
    """Keeps one bot connected and hands every event to all who listen."""

    def __init__(self, app: ChatApp) -> None:
        self.app = app
        self.connected = False
        # Why there is no connection, in words for the user.
        self.problem: ChatProblem | None = None
        self.listeners: list[Listener] = []
        # Who has not stored the last event yet.
        self._storing: dict[Listener, asyncio.Future] = {}
        self._again = asyncio.Event()
        self._task = asyncio.create_task(self._run(), name="chat_connection")

    def try_again(self) -> None:
        """Connect now if it waits to do so."""
        self._again.set()

    async def close(self) -> None:
        self._task.cancel()
        await asyncio.gather(self._task, return_exceptions=True)
        await self.app.close()

    async def _run(self) -> None:
        wait = FIRST_WAIT_S
        while True:
            try:
                async for event in self.app.receive():
                    if isinstance(event, Connected):
                        self.connected, self.problem, wait = True, None, FIRST_WAIT_S
                    self._tell(event)
                    if self.app.confirms and self._storing:
                        await asyncio.wait(self._storing.values())
            except ChatRefused as exc:
                self.problem, wait = exc.problem, REFUSED_WAIT_S
                logger.warning("A chat app refuses the connection", error=exc.message)
            except Exception as exc:  # noqa: BLE001 - it connects again
                name = type(exc).__name__
                self.problem = ChatProblem(
                    f"No connection ({name}). KT tries again.",
                    "no_connection",
                    {"error": name},
                )
                logger.warning("A chat connection broke", error=str(exc))
            self.connected = False
            self._again.clear()
            try:
                await asyncio.wait_for(self._again.wait(), wait)
            except asyncio.TimeoutError:
                pass
            wait = min(wait * 2, LONGEST_WAIT_S)

    def release(self, listener: Listener) -> None:
        """Wait no longer for one that has left."""
        storing = self._storing.pop(listener, None)
        if storing is not None and not storing.done():
            storing.set_result(None)

    def _tell(self, event: ChatEvent) -> None:
        self._storing = {}
        for listener in list(self.listeners):
            try:
                self._storing[listener] = listener(event)
            except Exception:  # noqa: BLE001 - the others still hear it
                logger.exception("A listener of a chat connection failed")


_open: dict[tuple[type[ChatApp], str], Connection] = {}


def join(kind: type[ChatApp], token: str, listener: Listener) -> Connection:
    """Listen to the bot of ``token``; it is connected when the first one joins."""
    key = (kind, token)
    connection = _open.get(key)
    if connection is None:
        connection = _open[key] = Connection(kind(token))
    connection.listeners.append(listener)
    if connection.connected:
        listener(Connected())
    connection.try_again()
    return connection


async def leave(connection: Connection, listener: Listener) -> None:
    """Stop listening; the last one closes the connection."""
    if listener in connection.listeners:
        connection.listeners.remove(listener)
    if connection.listeners:
        connection.release(listener)
        return
    for key, known in list(_open.items()):
        if known is connection:
            del _open[key]
    await connection.close()


__all__ = ["Connection", "Listener", "join", "leave"]
