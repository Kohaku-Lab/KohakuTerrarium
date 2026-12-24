"""A window of the kept browser on the desktop, for a hand that works at the screen."""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.browser.downloads import reserve_path, safe_filename
from kohakuterrarium.browser.errors import BrowserError, PageClosedError
from kohakuterrarium.browser.kept.run import Run
from kohakuterrarium.browser.protocol import (
    DialogDriver,
    DownloadDriver,
    LaunchedProcesses,
    PageDriver,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

Bounds = tuple[int, int, int, int]
CLOSE_S = 5.0


class KeptWindow:
    """One window and the pages in it; an event sink of the browser that shows it.

    Files that its pages download are saved in ``downloads``. A dialog of a page is not
    drawn in the window: it waits in ``dialog``, and its page waits for the answer.
    """

    def __init__(
        self,
        run: Run,
        over: Callable[["KeptWindow"], Awaitable[None]],
        downloads: Path | None,
    ) -> None:
        self.run = run
        self._tell_over = over
        self._downloads = downloads
        self._pages: list[PageDriver] = []
        self._over = asyncio.Event()
        self._work: set[asyncio.Task] = set()
        self.pid = 0
        self.window_id = 0
        self.dialog: DialogDriver | None = None
        run.windows.add(self)
        run.routing.join(self)

    async def show(self, address: str, bounds: Bounds | None) -> None:
        """Learn which window it is, and give it its place and its page."""
        self.pid = (await self.run.browser.process_ids())[0]
        self.window_id = await _window_of(self._page)
        if bounds is not None:
            place = dict(zip(("left", "top", "width", "height"), bounds))
            await self.send(
                "Browser.setWindowBounds",
                {"windowId": self.window_id, "bounds": place},
            )
        if address:
            await self.send("Page.navigate", {"url": address})

    @property
    def _page(self) -> PageDriver:
        if self._over.is_set() or not self._pages:
            raise PageClosedError("the browser window was closed")
        return self._pages[0]

    def is_open(self) -> bool:
        return not self._over.is_set() and self.run.alive()

    async def send(
        self, method: str, params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """The answer of its first page to a command of the DevTools protocol."""
        return await self._page.devtools(method, params)

    async def bounds(self) -> dict[str, Any]:
        """Its place, size and state, as the browser counts them."""
        asked = {"windowId": self.window_id}
        return (await self.send("Browser.getWindowBounds", asked))["bounds"]

    async def answer(self, accept: bool, text: str | None = None) -> None:
        """Answer the dialog that a page waits for."""
        dialog, self.dialog = self.dialog, None
        if dialog is not None:
            await (dialog.accept(text) if accept else dialog.dismiss())

    async def close(self) -> None:
        """Close its pages; the browser goes with whoever uses it last."""
        if self._over.is_set():
            return
        await self._take_tabs()
        closing = [page.close(CLOSE_S) for page in self._pages]
        await asyncio.gather(*closing, return_exceptions=True)
        await self._end()

    async def closed(self) -> None:
        await self._over.wait()

    async def _end(self) -> None:
        if not self._over.is_set():
            self._over.set()
            await self._tell_over(self)

    async def _take_tabs(self) -> None:
        """Take the tabs that were opened in the window by its own buttons."""
        for page in self.run.routing.unowned():
            try:
                here = await _window_of(page) == self.window_id
            except BrowserError:
                continue
            if here:
                self.run.routing.give(page, self)

    async def _end_if_empty(self) -> None:
        await self._take_tabs()
        if not self._pages:
            await self._end()

    def _go_on(self, work: Awaitable[None]) -> None:
        task = asyncio.ensure_future(work)
        self._work.add(task)
        task.add_done_callback(self._work.discard)

    # ── what the browser tells ───────────────────────────────────────

    def page_opened(self, page: PageDriver) -> None:
        self._pages.append(page)

    def page_closed(self, page: PageDriver) -> None:
        if page in self._pages:
            self._pages.remove(page)
        if not self._pages and not self._over.is_set():
            self._go_on(self._end_if_empty())

    def disconnected(self) -> None:
        self._pages.clear()
        self._go_on(self._end())

    def download_started(self, page: PageDriver, download: DownloadDriver) -> None:
        if self._downloads is not None:
            self._go_on(self._save(download))

    async def _save(self, download: DownloadDriver) -> None:
        name = safe_filename(download.suggested_filename)
        try:
            path = await asyncio.to_thread(reserve_path, self._downloads, name)
            await download.save_as(str(path))
        except (BrowserError, OSError) as exc:
            logger.warning("A download was not saved", error=str(exc))

    def launch_started(self, processes: LaunchedProcesses) -> None:
        """The browser is looked after by whoever launched it."""

    def notice(self, text: str) -> None:
        """Nobody reads notices here."""

    def dialog_opened(self, page: PageDriver, dialog: DialogDriver) -> None:
        self.dialog = dialog

    def navigation_started(self, page: PageDriver, url: str | None = None) -> None:
        """Where a page goes is seen in the window."""

    def window_opening(self, page: PageDriver) -> None:
        """A new window arrives as a page."""

    def popup_opened(self, opener: PageDriver, page: PageDriver) -> None:
        """It arrived as a page already."""


async def _window_of(page: PageDriver) -> int:
    return (await page.devtools("Browser.getWindowForTarget"))["windowId"]
