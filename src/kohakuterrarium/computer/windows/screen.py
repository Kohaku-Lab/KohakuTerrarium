"""The screen of one creature on Windows: its own windows and nothing else."""

import base64
from typing import Any

from kohakuterrarium.computer.errors import UserWorksHereError
from kohakuterrarium.computer.places.protocol import AtWork, Region, Window, Words
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.shared.picture import VIEW_QUALITY
from kohakuterrarium.computer.shared.words import words_of

NONE_SEEN = -1


class WindowsScreen:
    """The ``Screen`` of a desk; all connections to it share one hand."""

    note = ""
    away = False

    def __init__(self, hand: HandConnection, size: tuple[int, int]) -> None:
        self._hand = hand
        self._size = size
        # the number of the look that was given last
        self._seen = NONE_SEEN
        self.at_work: AtWork | None = None

    @classmethod
    async def connect(cls, hand: HandConnection) -> "WindowsScreen":
        size = await hand.ask("size")
        return cls(hand, (size["width"], size["height"]))

    @property
    def size(self) -> tuple[int, int]:
        return self._size

    @property
    def alive(self) -> bool:
        return self._hand.alive

    async def picture(
        self, region: Region | None = None, *, pointer: bool = True
    ) -> bytes:
        return base64.b64decode(
            (await self._hand.ask("picture", region=region))["data"]
        )

    async def view(
        self,
        *,
        fresh: bool = False,
        fit: tuple[int, int] | None = None,
        quality: int = VIEW_QUALITY,
        wait: float = 0.0,
    ) -> bytes | None:
        said = await self._hand.aside(
            "view",
            seen=NONE_SEEN if fresh else self._seen,
            fit=fit,
            quality=quality,
            wait=wait,
        )
        self._seen = said["number"]
        return base64.b64decode(said["data"]) if said["data"] else None

    async def windows(self) -> list[Window]:
        return [Window(**row) for row in (await self._hand.ask("windows"))["windows"]]

    async def others(self) -> list[str]:
        return (await self._hand.ask("others"))["titles"]

    async def show(self, title: str) -> bool:
        found = (await self._hand.ask("show", title=title))["found"]
        if found:
            self.at_work = AtWork(**found)
        return bool(found)

    async def words(self, region: Region | None = None) -> list[Words]:
        return words_of((await self._hand.ask("words", region=region))["words"])

    async def exists(self, path: str) -> bool:
        return (await self._hand.ask("exists", path=path))["exists"]

    async def perform(self, step: dict[str, Any]) -> dict[str, Any] | None:
        answer = await self._hand.ask("step", step=step)
        if "busy" in answer:
            raise UserWorksHereError(answer["busy"])
        if "window" in answer:
            self.at_work = AtWork(**answer["window"])
        return answer["note"]

    async def let_go(self) -> None:
        await self._hand.ask("let_go")

    async def close(self) -> None:
        """The hand goes on, as the programs of the desk end with it."""
