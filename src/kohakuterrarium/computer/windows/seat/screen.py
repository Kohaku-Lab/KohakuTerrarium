"""The screen of the second seat."""

from typing import Any

from kohakuterrarium.computer.errors import ScreenError, ScreenLostError
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.shared.desktop import DesktopScreen
from kohakuterrarium.computer.windows.seat import sessions
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

CLOSED = (
    "the second Windows seat is not connected any more, as after a restart or sleep of "
    "the computer; only the user can open it again, in the settings under computer use"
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

    def __init__(self, hand: HandConnection, size: tuple[int, int]) -> None:
        super().__init__(hand, size)
        self.cards: list[dict[str, Any]] = []

    @classmethod
    async def connect(cls, hand: HandConnection) -> "SeatScreen":
        size = await hand.ask("size")
        return cls(hand, (size["width"], size["height"]))

    async def picture(self, region=None, *, pointer: bool = True) -> bytes:
        data = await super().picture(region, pointer=pointer)
        if region is None:
            await self._look_at_cards()
        return data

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


def _told(card: dict[str, Any]) -> str:
    how = (VULKAN if card["vulkan"] else "") + CHROMIUM
    return CARD.format(how=how.format(**card), **card)
