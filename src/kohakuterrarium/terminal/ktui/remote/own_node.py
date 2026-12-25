"""The process in which a server runs its own creatures, as ktui tells of it."""

import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.hosting.stopped_words import (
    HANGS,
    RESTARTING,
    STANDS,
    STANDS_UNTIL,
)
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.remote.session import RemoteSession

# Ending a process and starting the next one, with time for its turns to end.
RESTART_SECONDS = 60.0
# The states in which nothing of the creatures can be read.
HOLDS_UP = ("busy", "restarting", "stopped")


class OwnNode:
    """``RemoteSession.node``: what holds up the creatures of the session, and the way out."""

    def __init__(self, session: "RemoteSession") -> None:
        self._session = session
        self._state: dict[str, Any] = {}
        self._asking = False
        # called when there is something else to say
        self.on_change: Callable[[], None] = lambda: None

    async def read(self) -> None:
        """Asks the server; one without such a process has nothing to tell."""
        try:
            self._know(await self._session.get("/api/node"))
        except RemoteError:
            self._know(None)

    def forget(self) -> None:
        """The server is out of reach: nothing is known."""
        self._know(None)

    def _know(self, state: dict[str, Any] | None) -> None:
        held_up = self._state.get("state") in HOLDS_UP
        self._state = state or {}
        self.on_change()
        if held_up and self._state.get("state") == "ready" and self._session.undrawn:
            self._session.read_again()

    @property
    def _now(self) -> str:
        """Its state, while creatures of this session live in it."""
        creatures = self._session.creatures.values()
        here = any(one.home == HOST_NODE for one in creatures)
        return str(self._state.get("state") or "") if here else ""

    @property
    def restarts(self) -> bool:
        return self._now == "restarting"

    @property
    def stands(self) -> str:
        """``hangs`` or ``stopped`` while the user can start it again, else nothing."""
        if self._now == "stopped":
            return "stopped"
        return "hangs" if self._now and self._state.get("hangs") else ""

    @property
    def sentence(self) -> str:
        """What there is to say of it; empty for nothing."""
        if self.restarts:
            return say(RESTARTING)
        match self.stands, self._state.get("next_try"):
            case "hangs", _:
                return say(HANGS, time=_clock_time(self._state["since"]))
            case "stopped", None:
                return say(STANDS)
            case "stopped", at:
                return say(STANDS_UNTIL, time=_clock_time(at))
        return ""

    async def start_again(self) -> None:
        """Ends one that hangs and starts the next, or starts a stopped one now."""
        if self._asking or not (stands := self.stands):
            return
        way = "restart" if stands == "hangs" else "start"
        self._asking = True
        try:
            self._know(
                await self._session.post(f"/api/node/{way}", None, RESTART_SECONDS)
            )
        except RemoteError as exc:
            self._session.on_state("error", str(exc))
        finally:
            self._asking = False


def _clock_time(at: float) -> str:
    return time.strftime("%H:%M", time.localtime(at))
