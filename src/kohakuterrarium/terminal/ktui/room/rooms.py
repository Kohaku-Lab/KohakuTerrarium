"""The channels of the session on screen: what is new in each and what was decided there.

The session keeps both, so they are the same here, on the web page and after a restart.
"""

import asyncio
import time
from collections import Counter
from collections.abc import Awaitable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.studio.node.sessions import rooms as here
from kohakuterrarium.studio.sessions.rooms import stop_team
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.room.lines import by_user
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.terrarium.events import EventFilter, EventKind
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.session.reading import readable_store
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network.address import named

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

logger = get_logger(__name__)

# another client may read or decide without a message coming (seconds)
LOOK_EVERY = 10.0
# several messages that come together are one look
SETTLE = 0.2
FOUND = 50


class Rooms:
    """``Chrome.rooms``: asks the session's store, or the server it runs in."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.states: dict[str, dict[str, Any]] = {}
        # what came in channels of which nothing is kept: their session is not saved
        self._heard: Counter[str] = Counter()
        # the channel whose decisions were read last, and what they were then
        self._decided_of: tuple = ()
        self._wake = asyncio.Event()
        self.loaded = asyncio.Event()

    @property
    def _graph(self) -> str:
        return self.shell.focused.creature.graph_id

    # -- what is known --------------------------------------------------

    def unread(self, name: str) -> int:
        """New messages of a channel; none in the one that is being read."""
        if self._is_read(name):
            return 0
        state = self.states.get(name)
        return self._heard[name] if state is None else int(state["new"])

    def new_mark(self, name: str) -> str:
        """The number of new messages; with an ``@``, of those that speak to the user."""
        new = self.unread(name)
        to_you = new and int((self.states.get(name) or {}).get("to_you") or 0)
        return f"@{to_you}" if to_you else str(new or "")

    def all_unread(self) -> int:
        return sum(map(self.unread, {*self.states, *self._heard}))

    def _is_read(self, name: str) -> bool:
        shown = self.shell.chrome.channel
        return shown is not None and shown.name == name and shown.on_screen

    def is_kept(self) -> bool:
        """Whether the session keeps what is decided and said in it; tells the user if not."""
        engine = self.shell.engine
        kept = self._server() or readable_store(engine, self._graph) is not None
        if not kept:
            self.shell.app.notify(say("this session is not saved"), "warning")
        return bool(kept)

    def first_new(self, name: str) -> str:
        return str((self.states.get(name) or {}).get("first_new") or "")

    # -- following ------------------------------------------------------

    async def follow(self) -> None:
        """Keeps :attr:`states` as the session has it."""
        listening = asyncio.create_task(self._listen())
        try:
            while True:
                self._wake.clear()
                await self.look()
                self.loaded.set()
                try:
                    await asyncio.wait_for(self._wake.wait(), LOOK_EVERY)
                    await asyncio.sleep(SETTLE)
                except asyncio.TimeoutError:
                    pass
        finally:
            listening.cancel()

    async def _listen(self) -> None:
        kinds = {EventKind.CHANNEL_MESSAGE}
        async for event in self.shell.engine.subscribe(EventFilter(kinds=kinds)):
            self.again()
            name = event.channel
            if name in self.states or event.graph_id != self._graph:
                continue
            if not self._is_read(name) and not by_user(event.payload or {}):
                self._heard[name] += 1
                self.shell.refresh()

    def again(self) -> None:
        """Something changed: ask now."""
        self._wake.set()

    async def look(self) -> None:
        states = await self._ask(self._states())
        if states is None:
            return
        shown = self.shell.chrome.channel
        state = states.get(shown.name) if shown is not None else None
        mark = state and (shown.name, state["decisions"], state["decided_last"])
        if mark and mark != self._decided_of:
            rows = await self.decisions(shown.name)
            self._decided_of = mark
            shown.decisions_changed({row["message_id"] for row in rows})
        if shown is not None and shown.on_screen:
            self._heard.pop(shown.name, None)
        if state and shown.on_screen:
            if shown.came_back:
                shown.begin_new(state["first_new"])
            if state["new"]:
                self.states = states
                await self.read(shown.name)
                states = self.states
        elif state and state["new"]:
            shown.came_back = True
        if states != self.states:
            self.states = states
            self.shell.refresh()

    async def _ask(self, answer: Awaitable[Any]) -> Any:
        """The answer, or None from a server that does not know channels this way."""
        try:
            return await answer
        except (KeyError, RemoteError) as exc:
            logger.debug("Channels not looked at", error=str(exc))
            return None

    # -- asking and telling ---------------------------------------------

    def _server(self) -> Any:
        """The session in a server, or None for one that runs here."""
        return getattr(self.shell.engine, "session", None)

    def _path(self, name: str, what: str) -> str:
        channel = named(name)
        return (
            f"/api/sessions/rooms/{named(self._server().session_id)}/{channel}/{what}"
        )

    def _args(self, name: str) -> tuple[Any, dict[str, Any]]:
        service = LocalTerrariumService(self.shell.engine)
        return service, {"graphs": [self._graph], "room": name}

    async def _states(self) -> dict[str, dict[str, Any]]:
        server = self._server()
        if server is not None:
            told = await server.get("/api/sessions/rooms") or {}
            # a team over several machines goes by one name, whoever is on screen
            return told.get(server.session_id) or told.get(self._graph) or {}
        told = await here.states(LocalTerrariumService(self.shell.engine))
        return told.get(self._graph) or {}

    async def read(self, name: str) -> None:
        """The user has read a channel."""
        if not self.first_new(name):
            return
        self.states[name] = {**self.states[name], "new": 0, "first_new": ""}
        if self._server() is not None:
            await self._ask(self._server().post(self._path(name, "read"), {}))
            return
        service, args = self._args(name)
        await here.read_up_to(service, **args)

    async def stop(self, name: str) -> None:
        """Stop everybody who works in a channel."""
        if self._server() is None:
            service = LocalTerrariumService(self.shell.engine)
            await stop_team(service, self._graph, name)
            return
        try:
            await self._server().post(self._path(name, "stop"), {})
        except RemoteError as exc:
            self.shell.app.notify(str(exc), "error")

    async def read_now(self, name: str) -> None:
        """Have those read what waits for them in a channel who would later."""
        if self._server() is None:
            service, args = self._args(name)
            found = await here.read_now(service, **args)
        else:
            path = self._path(name, "read-now")
            found = (await self._ask(self._server().post(path, {})) or {}).get(
                "readers"
            )
        if not found:
            said = say("nobody has anything left to read here")
            self.shell.app.notify(said, "info")

    async def decisions(self, name: str) -> list[dict[str, Any]]:
        """The messages that settled something, newest first."""
        if self._server() is not None:
            told = await self._ask(self._server().get(self._path(name, "decisions")))
            return (told or {}).get("messages") or []
        service, args = self._args(name)
        return await here.decisions(service, **args)

    async def decide(self, name: str, message_id: str, decided: bool) -> None:
        """Mark a message as a decision, or take the mark away."""
        if not self.is_kept():
            return
        if self._server() is None:
            service, args = self._args(name)
            await here.decide(
                service,
                **args,
                message_id=message_id,
                decided=decided,
                at=time.time(),
            )
            self.again()
            return
        path = self._path(name, f"decisions/{named(message_id)}")
        try:
            if decided:
                await self._server().put(path, {})
            else:
                await self._server().delete(path)
        except RemoteError as exc:
            self.shell.app.notify(str(exc), "error")
        self.again()

    async def find(self, name: str, words: str) -> dict[str, Any]:
        """The newest messages with all ``words``, and whether there are ``more``."""
        if self._server() is not None:
            path = self._path(name, "find")
            told = await self._ask(self._server().get(path, q=words, limit=FOUND))
            return told or {"messages": [], "more": False}
        service, args = self._args(name)
        return await here.find(service, **args, words=words, limit=FOUND)


__all__ = ["Rooms"]
