"""The user's part of a screen: the live picture, and mouse and keyboard on it.

The user's input goes to the screen at once, unless the creature is in the middle of
a list of steps: then the user takes over first, which ends that list.

Frames to the panel are ``{"type": "state", …}`` and ``{"type": "frame",
"jpeg": bytes}``, and ``{"type": "missed", "sent": bool}`` when an input of the
user did not reach the screen, or may not have. The panel sends ``start``, ``take``,
``give_back``, ``keep`` and ``{"type": "input", "step": {…}}``. What a step may be
is for the screen to say: a browser also knows an address and its tabs.

Pictures are taken when the screen changes. A panel that sends ``{"type": "view",
"fit": [width, height] | null}`` gets them no larger than that and says ``shown``
after each; the next one waits for it, so a slow line gets fewer pictures, not old ones.

With ``"card": true`` in ``view`` the panel is a card in the conversation: the state
also has what the screen shows (``title``, ``url``) and whether that is ``private``,
and while it is, no picture is sent.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

from kohakuterrarium.errors import KTError
from kohakuterrarium.screen.backlog import Backlog
from kohakuterrarium.screen.control import USER
from kohakuterrarium.screen.errors import InputLeftOutError, InputUnsureError
from kohakuterrarium.screen.source import (
    MOVING_QUALITY,
    STILL_QUALITY,
    Glance,
    HearingView,
    Source,
    View,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Inputs with which the user only looks around.
LOOKING = frozenset({"move", "scroll"})
# How often the panel is told what is new beside the picture.
TELL_EVERY_S = 0.1
# One look at a screen that stands still.
STILL_S = 1.0
# After this long without a change, a moving picture is sent once more, sharp.
SETTLED_S = 0.15
MOVING_EVERY_S = 1 / 30
# A pause may last this much longer than asked for; the next one makes up for it.
LATE_S = 0.016
# Pictures on the way to a panel that says when it has shown one.
AHEAD = 2
# For a panel that does not say it.
UNPACED_EVERY_S = 0.2
# Pieces of sound on the way to a panel; more than these are late and left out.
SOUND_AHEAD = 16
# An input waits this long for a connection that is being made again.
HOLD_S = 2.0

Send = Callable[[dict[str, Any]], Awaitable[None]]
Receive = Callable[[], Awaitable[dict[str, Any]]]


class Panel:
    """One open panel on a creature's screen; it never starts one unasked."""

    def __init__(self, source: Source, send: Send, receive: Receive) -> None:
        self._source = source
        self._send = send
        self._receive = receive
        self._viewer: View | None = None
        self._connecting = asyncio.Lock()
        self._told: dict[str, Any] | None = None
        self._missing = False
        self._fit: tuple[int, int] | None = None
        self._refit = True
        self._paced = False
        self._card = False
        self._glance: Glance | None = None
        self._on_the_way = 0
        self._room = asyncio.Event()
        self._room.set()
        self._backlog = Backlog()
        self._hears = asyncio.Event()
        self._unheard = 0

    async def run(self) -> None:
        """Serve the panel until its connection ends, or another screen took this one's place."""
        self._source.control.come()
        parts = (self._report(), self._show(), self._sound(), self._listen())
        jobs = {asyncio.create_task(part) for part in (*parts, self._work())}
        try:
            done, _ = await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
            for job in done:
                job.result()
        finally:
            for job in jobs:
                job.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
            self._source.control.leave()
            await self._drop_viewer()

    async def _report(self) -> None:
        """Keep the panel told who has the screen and what goes on there."""
        was_offered = False
        while not self._source.over:
            await self._tell()
            offered = "returns_in" in self._told
            if offered and not was_offered:
                # what the user left pressed would stay so for the creature
                try:
                    await self._let_go()
                except KTError as exc:
                    logger.debug("Nothing was let go", error=str(exc))
            was_offered = offered
            await asyncio.sleep(TELL_EVERY_S)

    async def _show(self) -> None:
        while True:
            try:
                if self._source.running:
                    await self._follow(await self._connected())
            except KTError as exc:
                logger.debug("The view of a screen ended", error=str(exc))
            await self._drop_viewer()
            await asyncio.sleep(TELL_EVERY_S)

    async def _follow(self, viewer: View) -> None:
        """Send pictures while the screen runs: quick ones while it moves, then a sharp one."""
        self._refit = True
        last, due, blurred, settled = 0.0, 0.0, False, False
        while self._source.running and viewer is self._viewer:
            await self._room.wait()
            fresh, self._refit = self._refit or settled, False
            began = time.monotonic()
            moving = not fresh and began - last < SETTLED_S
            wait = SETTLED_S if blurred else STILL_S
            if self._card and await self._withheld():
                await asyncio.sleep(STILL_S)
                continue
            picture = await viewer.view(
                fresh=fresh,
                fit=self._fit,
                quality=MOVING_QUALITY if moving else STILL_QUALITY,
                wait=wait,
            )
            if picture is not None and self._card and await self._withheld():
                continue
            if picture is None:
                # less than the whole wait: an input of the user came between
                settled = blurred and time.monotonic() - began >= wait
                continue
            last, blurred, settled = time.monotonic(), moving, False
            await self._send_picture(picture)
            every = MOVING_EVERY_S if self._paced else UNPACED_EVERY_S
            due = max(due, began - LATE_S) + every
            await asyncio.sleep(max(0.0, due - time.monotonic()))

    async def _sound(self) -> None:
        """Send what plays there while the panel wants to hear it and the screen runs."""
        while True:
            await self._hears.wait()
            viewer = None
            try:
                if self._source.running:
                    viewer = await self._connected()
                    await self._play(viewer)
            except KTError as exc:
                # one that was lost is made again, and heard again with it
                stands = viewer is not None and viewer is self._viewer
                if self._source.running and stands and viewer.alive:
                    await self._mute(str(exc))
            await asyncio.sleep(TELL_EVERY_S)

    async def _play(self, viewer: View) -> None:
        if not isinstance(viewer, HearingView):
            return await self._mute()
        hearing = await viewer.hear()
        self._unheard = 0
        try:
            while self._hears.is_set() and viewer is self._viewer:
                piece = await hearing.next()
                if any(piece) and self._unheard < SOUND_AHEAD:
                    self._unheard += 1
                    await self._send({"type": "sound", "pcm": piece})
        finally:
            await hearing.close()

    async def _mute(self, error: str = "") -> None:
        self._hears.clear()
        await self._send({"type": "muted", "error": error})

    async def _withheld(self) -> bool:
        """Whether a card shows no picture now; the first one after that is a fresh one."""
        try:
            self._glance = await self._source.glance()
        except KTError as exc:
            # a page that loads: the card keeps what it shows
            logger.debug("What a screen shows is not known", error=str(exc))
            self._refit = True
            return True
        self._refit = self._refit or self._glance.private
        return self._glance.private

    async def _send_picture(self, picture: bytes) -> None:
        if self._paced:
            self._on_the_way += 1
            if self._on_the_way >= AHEAD:
                self._room.clear()
        await self._send({"type": "frame", "jpeg": picture})

    def _set_view(self, fit: Any) -> None:
        self._paced = True
        sides = fit if isinstance(fit, (list, tuple)) and len(fit) == 2 else ()
        wanted = tuple(side for side in sides if type(side) is int and side > 0)
        fit = wanted if len(wanted) == 2 else None
        self._refit = self._refit or fit != self._fit
        self._fit = fit

    async def _listen(self) -> None:
        """Take in what the panel sends. What is about the pictures counts at once, as an
        input may take the screen a while."""
        while True:
            message = await self._receive()
            match message.get("type"):
                case "view":
                    self._card = message.get("card") is True
                    self._set_view(message.get("fit"))
                case "shown":
                    self._on_the_way = max(0, self._on_the_way - 1)
                    self._room.set()
                case "sound":
                    (self._hears.set if message.get("on") else self._hears.clear)()
                case "heard":
                    self._unheard = max(0, self._unheard - 1)
                case _:
                    self._backlog.add(message)

    async def _work(self) -> None:
        while True:
            message = await self._backlog.next()
            try:
                await self._take_message(message)
            except KTError as exc:
                await self._tell(error=str(exc))

    async def _take_message(self, message: dict[str, Any]) -> None:
        control = self._source.control
        match message.get("type"):
            case "start":
                await self._connected()
            case "take":
                await self._connected()
                control.take()
            case "give_back":
                await self._let_go()
                control.hand_back()
            case "keep":
                control.touch()
            case "input" if self._source.running and self._usable:
                await self._input(message.get("step"))

    @property
    def _usable(self) -> bool:
        return self._source.control.holder == USER or not self._source.doing

    def _count(self, step: dict[str, Any]) -> None:
        """Note what the user does; a pointer that only passes over takes nothing, and
        keeps nothing that was not taken over."""
        control = self._source.control
        if step["do"] == "move" and not (control.taken_over or control.pressed):
            return
        control.use(step["do"], looking=step["do"] in LOOKING)
        if step["do"] in ("down", "up"):
            control.pressed = step["do"] == "down"

    async def _input(self, step: Any) -> None:
        viewer = await self._connected()
        try:
            for one in self._source.checked(step, viewer.size):
                self._count(one)
                await self._perform(viewer, one)
        except InputUnsureError:
            await self._send({"type": "missed", "sent": True})
        except InputLeftOutError as exc:
            # a pointer beyond the edge or an unknown key of the user's keyboard
            logger.debug("An input of the user was left out", error=str(exc))

    async def _perform(self, viewer: View, step: dict[str, Any]) -> None:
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
            "place": self._source.where,
            "running": self._source.running,
            "doing": self._source.doing,
            **self._source.about(),
            **self._source.steps.state(),
            # the screen may be turned while the creature does not look
            "size": list((self._viewer or self._source).size or ()),
            "slow": self._viewer is not None and self._viewer.slow,
            **self._source.control.state(),
        }
        if self._card and self._glance is not None:
            state |= self._glance.told()
        if error:
            await self._send({**state, "error": error})
        elif state != self._told:
            await self._send(state)
        self._told = state

    async def _connected(self) -> View:
        async with self._connecting:
            if self._viewer is None:
                self._viewer = await self._source.viewer()
            return self._viewer

    async def _drop_viewer(self) -> None:
        viewer, self._viewer = self._viewer, None
        if viewer is not None:
            await viewer.close()
