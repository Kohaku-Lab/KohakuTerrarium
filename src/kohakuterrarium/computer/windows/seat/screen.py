"""The screen of the second seat."""

import asyncio
from collections.abc import Coroutine
from typing import Any

from kohakuterrarium.computer.errors import ScreenError, ScreenLostError
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.shared.desktop import DesktopScreen
from kohakuterrarium.computer.windows.seat import sessions
from kohakuterrarium.computer.windows.seat.pointer import Point, PointerWatch
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

CLOSED = (
    "the second Windows seat is not connected any more, as after a restart or sleep of "
    "the computer; only the user can open it again, in the settings under computer use"
)
STOPPED = (
    "stopped: the user's own pointer moved with what was done in the second seat. Nothing "
    "more can be done there until the user lets it go on, in the settings under computer "
    "use; tell them"
)
CARD = (
    "{program} draws on {card}, while {better} is in this computer too. If it has to be "
    "fast, start it again on that card: {how}."
)
VULKAN = (
    "a program with Vulkan takes the environment variable VK_DRIVER_FILES={vulkan}; "
)
CHROMIUM = "one made with Chromium takes --use-adapter-luid={better_id}"


class SeatConnection(HandConnection):
    """The line to the program in the seat; nothing works while nobody shows the seat."""

    @property
    def alive(self) -> bool:
        return super().alive and sessions.connected_seat() is not None

    async def ask(
        self, op: str, *, gives_way: bool = False, **values: Any
    ) -> dict[str, Any]:
        try:
            return await super().ask(op, gives_way=gives_way, **values)
        except ScreenError as exc:
            if sessions.connected_seat() is None:
                raise ScreenLostError(CLOSED) from exc
            raise


class SeatScreen(DesktopScreen):
    """The seat of the user, over a line of its own."""

    def __init__(
        self, hand: HandConnection, size: tuple[int, int], watch: PointerWatch
    ) -> None:
        super().__init__(hand, size)
        self._watch = watch
        self.guarded = True
        self.cards: list[dict[str, Any]] = []

    @classmethod
    async def connect(cls, hand: HandConnection, watch: PointerWatch) -> "SeatScreen":
        size = await hand.ask("size")
        return cls(hand, (size["width"], size["height"]), watch)

    async def picture(self, region=None, *, pointer: bool = True) -> bytes:
        data = await super().picture(region, pointer=pointer)
        if region is None:
            await self._look_at_cards()
        return data

    async def perform(self, step: dict[str, Any]) -> dict[str, Any] | None:
        """Do a step; while ``guarded``, it ends when the user's pointer moves with it."""
        if not self.guarded:
            return await super().perform(step)
        if self._watch.stopped:
            raise ScreenError(STOPPED)
        if step["do"] == "run":
            return await super().perform(step)
        with self._watch.during(self.size, _place_of(step)):
            return await self._until_stopped(super().perform(step))

    async def _until_stopped(self, work: Coroutine[Any, Any, Any]) -> Any:
        loop, stopped = asyncio.get_running_loop(), asyncio.Event()
        doing = asyncio.create_task(work)
        waiting = asyncio.create_task(stopped.wait())
        try:
            with self._watch.telling(lambda: loop.call_soon_threadsafe(stopped.set)):
                if self._watch.stopped:
                    stopped.set()
                await asyncio.wait({doing, waiting}, return_when="FIRST_COMPLETED")
            if not doing.done():
                raise ScreenError(STOPPED)
            return doing.result()
        finally:
            waiting.cancel()
            doing.cancel()
            await asyncio.gather(doing, waiting, return_exceptions=True)

    async def _look_at_cards(self) -> None:
        try:
            self.cards = (await self._hand.ask("cards"))["cards"]
        except ScreenLostError:
            raise
        except ScreenError as exc:
            logger.warning("The seat does not tell its graphics cards", error=str(exc))

    @property
    def note(self) -> str:
        return " ".join(map(_told, self.cards))


def _place_of(step: dict[str, Any]) -> Point | None:
    """Where a step puts the pointer first."""
    if "path" in step:
        return tuple(step["path"][0])
    return (step["x"], step["y"]) if "x" in step else None


def _told(card: dict[str, Any]) -> str:
    how = (VULKAN if card["vulkan"] else "") + CHROMIUM
    return CARD.format(how=how.format(**card), **card)
