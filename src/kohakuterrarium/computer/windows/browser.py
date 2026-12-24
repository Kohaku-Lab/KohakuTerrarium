"""KohakuTerrarium's own browser on a desk of Windows, among the other programs."""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.places.protocol import BrowserWindow, OpenBrowser
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.errors import KTError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

DOWNLOADS = "browser-downloads"
IS_OPEN = (
    "KohakuTerrarium's own browser is open, not the user's. {logins}. Files that it "
    f"downloads go to {DOWNLOADS} in the folder of your work"
)
KEEPS_LOGINS = (
    "Where a page needs a login, the user signs in there themselves with "
    '"Sign in to websites" in Settings > Computer and browser'
)
STARTS_EMPTY = "It starts empty each time, without any login"
NOT_FREE = (
    "KohakuTerrarium's own browser did not open ({why}), so this is the browser of the "
    "user with the user's logins"
)


class DeskBrowser:
    """The windows of that browser on one desk."""

    def __init__(self, hand: HandConnection, folder: Path) -> None:
        self._hand = hand
        self._folder = folder
        self._windows: list[BrowserWindow] = []
        # gives what opens one, or None where this creature has no part in it
        self.asks: Callable[[], OpenBrowser | None] | None = None

    @property
    def opens(self) -> OpenBrowser | None:
        return self.asks() if self.asks is not None else None

    async def open(self, address: str, bounds: list[int]) -> str:
        """Open a window at ``address``; raises ``KTError`` when none can."""
        opens = self.opens
        if opens is None:
            raise PlaceUnavailableError("it was closed in the settings")
        waiting = True

        @asynccontextmanager
        async def around() -> AsyncIterator[None]:
            # the browser enters it again for windows of others
            if not waiting:
                yield
                return
            await self._hand.ask("opening")
            came = False
            try:
                yield
                came = True
            finally:
                await self._hand.ask("opened", came=came)

        downloads = self._folder / DOWNLOADS
        try:
            window = await opens(
                address, tuple(bounds), around=around, downloads=downloads
            )
        finally:
            waiting = False
        self._windows.append(window)
        return IS_OPEN.format(logins=STARTS_EMPTY if opens.fresh else KEEPS_LOGINS)

    async def close(self) -> None:
        windows, self._windows = self._windows, []
        closing = (window.close() for window in windows)
        for fault in await asyncio.gather(*closing, return_exceptions=True):
            if isinstance(fault, KTError):
                logger.warning(
                    "A window of the browser did not close", error=str(fault)
                )
