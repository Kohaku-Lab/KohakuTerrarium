"""The screen of one creature: its own windows on the user's desktop and nothing else."""

import base64
from typing import Any

from kohakuterrarium.computer.errors import ScreenError, UserWorksHereError
from kohakuterrarium.computer.places.protocol import AtWork, Region, Window, Words
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.shared.quality import VIEW_QUALITY
from kohakuterrarium.computer.shared.words import words_of
from kohakuterrarium.computer.sound.recording import HandHearing, HandRecording
from kohakuterrarium.computer.behind.browser import NOT_FREE, DeskBrowser
from kohakuterrarium.errors import KTError

NONE_SEEN = -1


class DeskScreen:
    """The ``Screen`` of a desk; all connections to it share one hand."""

    note = ""
    away = False

    def __init__(
        self, hand: HandConnection, size: tuple[int, int], browser: DeskBrowser
    ) -> None:
        self._hand = hand
        self._browser = browser
        self._size = size
        # the number of the look that was given last
        self._seen = NONE_SEEN
        self.slow = False
        self.at_work: AtWork | None = None

    @classmethod
    async def connect(cls, hand: HandConnection, browser: DeskBrowser) -> "DeskScreen":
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
        said = await self._hand.aside(
            "view",
            seen=NONE_SEEN if fresh else self._seen,
            fit=fit,
            quality=quality,
            wait=wait,
        )
        self._seen, self.slow = said["number"], said["slow"]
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

    async def exists(self, path: str, text: str = "") -> bool:
        return (await self._hand.ask("exists", path=path, text=text))["exists"]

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

    async def listen(self, seconds: float) -> HandRecording:
        return await HandRecording.begin(self._hand, seconds)

    async def hear(self) -> HandHearing:
        return HandHearing(self._hand)

    async def let_go(self) -> None:
        await self._hand.ask("let_go")

    async def close(self) -> None:
        """The hand goes on, as the programs of the desk end with it."""
