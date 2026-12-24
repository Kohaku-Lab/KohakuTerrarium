"""The user's part of a screen: the live picture, and mouse and keyboard on it.

The user's input goes to the screen at once, unless the creature is in the middle of
a list of steps: then the user takes over first, which ends that list.

Frames to the panel are ``{"type": "state", …}`` and ``{"type": "frame",
"jpeg": bytes}``, and ``{"type": "missed", "sent": bool}`` when an input of the
user did not reach the screen, or may not have. The panel sends ``start``, ``take``,
``give_back``, ``keep`` and ``{"type": "input", "step": {…}}``.
"""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from typing import Any

from kohakuterrarium.computer.errors import (
    ComputerError,
    ScreenError,
    StepListError,
    StepUnsureError,
)
from kohakuterrarium.computer.places.protocol import Screen
from kohakuterrarium.computer.session.control import USER
from kohakuterrarium.computer.session.session import ComputerSession
from kohakuterrarium.computer.steps.check import checked_steps
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

WATCH_EVERY_S = 0.2
WORK_EVERY_S = 0.1
# An input waits this long for a connection that is being made again.
HOLD_S = 2.0
INPUTS = frozenset({"click", "move", "down", "up", "drag", "scroll", "key", "type"})

Send = Callable[[dict[str, Any]], Awaitable[None]]
Receive = Callable[[], Awaitable[dict[str, Any]]]


class Panel:
    """One open panel on the session's screen; it never starts a computer unasked."""

    def __init__(self, session: ComputerSession, send: Send, receive: Receive) -> None:
        self._session = session
        self._send = send
        self._receive = receive
        self._viewer: Screen | None = None
        self._connecting = asyncio.Lock()
        self._told: dict[str, Any] | None = None
        self._missing = False

    async def run(self) -> None:
        """Serve the panel until its connection ends."""
        self._session.control.come()
        jobs = {asyncio.create_task(self._show()), asyncio.create_task(self._listen())}
        try:
            done, _ = await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
            for job in done:
                job.result()
        finally:
            for job in jobs:
                job.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
            self._session.control.leave()
            await self._drop_viewer()

    async def _show(self) -> None:
        fresh, was_offered = True, False
        while True:
            await self._tell()
            offered = "returns_in" in self._told
            if self._session.running:
                try:
                    viewer = await self._connected()
                    if offered and not was_offered:
                        # what the user left pressed would stay so for the creature
                        await viewer.let_go()
                    was_offered = offered
                    picture = await viewer.view(fresh=fresh)
                    if picture is not None:
                        await self._send({"type": "frame", "jpeg": picture})
                    fresh = False
                except ComputerError as exc:
                    logger.debug("The view of a screen ended", error=str(exc))
                    fresh = True
                    await self._drop_viewer()
            elif self._viewer is not None:
                fresh = True
                await self._drop_viewer()
            busy = self._session.control.holder == USER
            await asyncio.sleep(WORK_EVERY_S if busy else WATCH_EVERY_S)

    async def _listen(self) -> None:
        while True:
            message = await self._receive()
            try:
                await self._take_message(message)
            except ComputerError as exc:
                await self._tell(error=str(exc))

    async def _take_message(self, message: dict[str, Any]) -> None:
        control = self._session.control
        match message.get("type"):
            case "start":
                await self._connected()
            case "take":
                await self._connected()
                control.take()
            case "give_back":
                await self._let_go()
                control.give_back()
            case "keep":
                control.touch()
            case "input" if self._session.running and self._usable:
                await self._input(message.get("step"))

    @property
    def _usable(self) -> bool:
        return self._session.control.holder == USER or not self._session.doing

    def _count(self, step: dict[str, Any]) -> None:
        """Note what the user does; a pointer that only passes over takes nothing."""
        control = self._session.control
        if step["do"] == "move" and control.holder != USER:
            return
        control.use()
        if step["do"] in ("down", "up"):
            control.pressed = step["do"] == "down"

    async def _input(self, step: Any) -> None:
        viewer = await self._connected()
        try:
            for one in checked_steps(step, viewer.size, INPUTS):
                self._count(one)
                await self._perform(viewer, one)
        except StepUnsureError:
            await self._send({"type": "missed", "sent": True})
        except (StepListError, ScreenError) as exc:
            # a pointer beyond the edge or an unknown key of the user's keyboard
            logger.debug("An input of the user was left out", error=str(exc))

    async def _perform(self, viewer: Screen, step: dict[str, Any]) -> None:
        """Do an input, unless the connection stays away; then the panel hears it.

        After one input that waited in vain, the next ones do not wait: the screen
        may look different by the time they would arrive.
        """
        self._missing = self._missing and viewer.away
        if not self._missing:
            sent = not viewer.away
            doing = asyncio.create_task(viewer.perform(step))
            try:
                while not doing.done():
                    was_away = viewer.away
                    await asyncio.wait({doing}, timeout=HOLD_S)
                    if not doing.done() and was_away and viewer.away:
                        break
                else:
                    return doing.result()
            finally:
                doing.cancel()
            self._missing = True
            await self._send({"type": "missed", "sent": sent})
        else:
            await self._send({"type": "missed", "sent": False})

    async def _let_go(self) -> None:
        if self._viewer is not None:
            await self._viewer.let_go()

    async def _tell(self, error: str = "") -> None:
        """Send the state when it is not what the panel was told last."""
        state = {
            "type": "state",
            "place": self._session.place.id,
            "running": self._session.running,
            "doing": self._session.doing,
            "window": asdict(at_work) if (at_work := self._session.at_work) else None,
            # the screen may be turned while the creature does not look
            "size": list((self._viewer or self._session).size or ()),
            **self._session.control.state(),
        }
        if error:
            await self._send({**state, "error": error})
        elif state != self._told:
            await self._send(state)
        self._told = state

    async def _connected(self) -> Screen:
        async with self._connecting:
            if self._viewer is None:
                self._viewer = await self._session.viewer()
            return self._viewer

    async def _drop_viewer(self) -> None:
        viewer, self._viewer = self._viewer, None
        if viewer is not None:
            await viewer.close()
