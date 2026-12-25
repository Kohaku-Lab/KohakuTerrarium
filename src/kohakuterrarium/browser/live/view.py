"""One panel's connection to a creature's browser."""

import asyncio
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.browser.errors import BrowserError, DriverError
from kohakuterrarium.screen.source import STILL_QUALITY
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.browser.driver.protocol import CastDriver
    from kohakuterrarium.browser.session.assembly import BrowserSession
    from kohakuterrarium.browser.tabs import Tab

logger = get_logger(__name__)

# Another tab may be in front after this long.
LOOK_S = 0.2
TITLES_EVERY_S = 1.0


class LiveView:
    """The tab in front, as pictures, and the user's hand on it."""

    away = False
    slow = False

    def __init__(self, session: "BrowserSession") -> None:
        self._session = session
        self._tab: Tab | None = None
        self._cast: CastDriver | None = None
        self._fit: tuple[int, int] | None = None
        self._titles_at = 0.0
        self._hears: Tab | None = None
        self._stop_hearing: Callable[[], None] | None = None

    @property
    def size(self) -> tuple[int, int]:
        return self._session.size

    async def view(
        self,
        *,
        fresh: bool = False,
        fit: tuple[int, int] | None = None,
        quality: int = STILL_QUALITY,
        wait: float = 0.0,
    ) -> bytes | None:
        try:
            picture = await self._picture(fresh, fit, quality, min(wait, LOOK_S))
        except DriverError as exc:
            logger.debug("A tab gave no picture", error=str(exc))
            await self._leave()
            await asyncio.sleep(LOOK_S)
            return None
        if time.monotonic() - self._titles_at >= TITLES_EVERY_S:
            self._titles_at = time.monotonic()
            self._session.read_titles_soon()
        return picture

    async def _picture(
        self, fresh: bool, fit: tuple[int, int] | None, quality: int, wait: float
    ) -> bytes | None:
        tab = self._session.tab_in_front
        if tab is not self._tab:
            await self._leave()
            self._tab = tab
        if tab is None:
            await asyncio.sleep(wait)
            return None
        if self._cast is None:
            self._cast = await tab.page.cast()
            fresh = True
        if fresh or fit != self._fit:
            self._fit = fit
            return await self._cast.start(fit, quality)
        picture = await self._cast.next(wait)
        if picture is not None and quality != self._cast.quality:
            return await self._cast.start(fit, quality)
        return picture

    async def perform(self, step: dict[str, Any]) -> None:
        self._hear_of_files(self._session.tab_in_front)
        await self._session.by_hand(step)

    def _hear_of_files(self, tab: "Tab | None") -> None:
        """Ask the user here for the files ``tab`` wants, once they work in it from here."""
        if tab is self._hears:
            return
        if self._stop_hearing is not None:
            self._stop_hearing()
            self._stop_hearing = None
        self._hears = tab
        if tab is not None:
            self._stop_hearing = tab.page.on_files(
                lambda chooser: self._session.asked_for_files(tab, chooser)
            )

    async def let_go(self) -> None:
        tab = self._session.tab_in_front
        if tab is not None:
            await tab.page.let_go()

    async def close(self) -> None:
        self._hear_of_files(None)
        await self._leave()

    async def _leave(self) -> None:
        cast, self._cast, self._tab = self._cast, None, None
        if cast is not None:
            try:
                await cast.close()
            except BrowserError as exc:
                logger.debug("The pictures of a tab ended", error=str(exc))
