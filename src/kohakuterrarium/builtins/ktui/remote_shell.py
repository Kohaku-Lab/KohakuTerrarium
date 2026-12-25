"""A ``!`` command of an attached ktui: it runs on the computer of the session, and goes on over
a gap of the connection."""

import asyncio
import platform
import uuid
from collections.abc import Awaitable, Callable
from contextlib import suppress
from functools import partial
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.ktui.remote_errors import RemoteError, Unanswered
from kohakuterrarium.builtins.ktui.remote_line import TRY_SECONDS
from kohakuterrarium.builtins.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.remote_proxies import RemoteAgent

# before a machine that did not answer the server is asked again
PAUSE_SECONDS = 2.0
# what the server says for a creature whose machine is silent or away
NOT_REACHED = (404, 504)


class RemoteShellLine:
    def __init__(self, agent: "RemoteAgent", line: str) -> None:
        self._session, self._line = agent.session, line
        self._agent = agent
        self._home = agent.session.home_of(agent.creature_id)
        self._path = agent._path("shell-lines")
        # by it the server knows a line that comes a second time
        self._id = uuid.uuid4().hex

    async def start(self) -> str:
        body = {"id": self._id, "line": self._line}
        with self._session.outbox.beside(f"!{self._line}"):
            self._there()
            where = await self._surely(
                partial(self._session.post, self._path, body, TRY_SECONDS), sent=False
            )
        if self._home:
            return self._home
        machine = str(where.get("machine") or "")
        return "" if machine == platform.node() else machine

    def _there(self) -> None:
        """Raises when the machine of the creature is away."""
        if (away := self._agent.absence) is not None:
            raise RemoteError(say("not run: {why}", why=away.why))

    async def news(self, after: int) -> dict[str, Any]:
        path = f"{self._path}/{self._id}"
        return await self._surely(partial(self._session.get, path, after=after))

    def stop(self) -> None:
        self._session.spawn(self._end())

    def leave(self) -> None:
        self.stop()

    async def _end(self) -> None:
        # leaving waits for it
        with self._session.outbox.beside(""):
            await self._surely(
                partial(self._session.delete, f"{self._path}/{self._id}")
            )

    async def _surely(
        self, call: Callable[[], Awaitable[Any]], sent: bool = True
    ) -> Any:
        """Asks until the machine of the creature has answered, however long it is away.
        ``sent``: it may have the line; one it cannot have is not kept for it."""
        unknown = False
        while True:
            try:
                return await self._session.surely(call)
            except Unanswered:
                sent = True
            except RemoteError as exc:
                if not self._home or exc.status not in NOT_REACHED:
                    raise
                if exc.status == 404:
                    # what the server knows of its machines, ktui hears a little later
                    with suppress(RemoteError):
                        await self._session.refresh_creatures()
                    if not sent:
                        self._there()
                    if unknown and self._agent.absence is None:
                        raise
                    unknown = self._agent.absence is None
            await asyncio.sleep(PAUSE_SECONDS)
