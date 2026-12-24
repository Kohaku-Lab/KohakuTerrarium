"""The screen of one creature on Windows: its own windows and nothing else."""

import asyncio
import base64
import io
from typing import Any

from kohakuterrarium.computer.errors import UserWorksHereError
from kohakuterrarium.computer.pictures import opened
from kohakuterrarium.computer.places.protocol import AtWork, Region, Window, Words
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.shared.words import words_of

VIEW_QUALITY = 70


class WindowsScreen:
    """The ``Screen`` of a desk; all connections to it share one hand."""

    note = ""
    away = False

    def __init__(self, hand: HandConnection, size: tuple[int, int]) -> None:
        self._hand = hand
        self._size = size
        self._seen: bytes | None = None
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

    async def view(self, *, fresh: bool = False) -> bytes | None:
        png = await self.picture()
        if png == self._seen and not fresh:
            return None
        self._seen = png
        return await asyncio.to_thread(_for_a_person, png)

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


def _for_a_person(png: bytes) -> bytes:
    out = io.BytesIO()
    opened(png).save(out, "JPEG", quality=VIEW_QUALITY)
    return out.getvalue()
