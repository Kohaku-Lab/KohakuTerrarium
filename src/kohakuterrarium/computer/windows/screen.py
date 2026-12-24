"""The screen of one creature on Windows: its own windows and nothing else."""

import asyncio
import base64
from typing import Any

from kohakuterrarium.computer.errors import ScreenError, UserWorksHereError
from kohakuterrarium.computer.pictures import opened
from kohakuterrarium.computer.places.protocol import AtWork, Region, Window, Words
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.shared.picture import for_a_person
from kohakuterrarium.computer.shared.quality import VIEW_QUALITY
from kohakuterrarium.computer.shared.watch import changed
from kohakuterrarium.computer.shared.words import words_of
from kohakuterrarium.computer.windows.browser import NOT_FREE, DeskBrowser
from kohakuterrarium.errors import KTError

NONE_SEEN = -1


def _drawn(png: bytes, fit: tuple[int, int] | None, quality: int) -> bytes:
    return for_a_person(opened(png), fit, quality)


class WindowsScreen:
    """The ``Screen`` of a desk; all connections to it share one hand."""

    note = ""
    away = False
    # Whether ``view`` follows the desk with the hand's own stream, or compares pictures.
    follows = False

    def __init__(
        self, hand: HandConnection, size: tuple[int, int], browser: DeskBrowser
    ) -> None:
        self._hand = hand
        self._browser = browser
        self._size = size
        # the number of the look that was given last
        self._seen = NONE_SEEN
        self._compared: bytes | None = None
        self.at_work: AtWork | None = None

    @classmethod
    async def connect(
        cls, hand: HandConnection, browser: DeskBrowser
    ) -> "WindowsScreen":
        size = await hand.ask("size")
        return cls(hand, (size["width"], size["height"]), browser)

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
        if not self.follows:
            png = await changed(lambda: self._look(fresh), wait)
            return png and await asyncio.to_thread(_drawn, png, fit, quality)
        said = await self._hand.aside(
            "view",
            seen=NONE_SEEN if fresh else self._seen,
            fit=fit,
            quality=quality,
            wait=wait,
        )
        self._seen = said["number"]
        return base64.b64decode(said["data"]) if said["data"] else None

    async def _look(self, fresh: bool) -> bytes | None:
        """The desk as it is now, or ``None`` when it looks as it did last."""
        png = await self.picture()
        if png == self._compared and not fresh:
            return None
        self._compared = png
        return png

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
        if step["do"] == "open" and self._browser.opens is not None:
            return await self._open(step)
        return await self._do(step)

    async def _open(self, step: dict[str, Any]) -> dict[str, Any]:
        """Open something; a website in KohakuTerrarium's own browser."""
        said = await self._do({**step, "kept": True})
        if "browser" not in said:
            return said
        try:
            return {"text": await self._browser.open(**said["browser"])}
        except ScreenError:
            raise
        except KTError as exc:
            await self._do(step)
            return {"text": NOT_FREE.format(why=exc)}

    async def _do(self, step: dict[str, Any]) -> dict[str, Any] | None:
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
