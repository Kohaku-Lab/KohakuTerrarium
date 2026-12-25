"""One running browser on the kept logins, and the part a session has in it."""

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager, nullcontext
from dataclasses import replace
from typing import Any

from kohakuterrarium.browser.driver.profiles import ProfileClaim, forget_if_released
from kohakuterrarium.browser.driver.protocol import BrowserDriver, EventSink, PageDriver
from kohakuterrarium.browser.kept.routing import Routing
from kohakuterrarium.browser.network.policy import EVERYTHING, Reach, ReachNow
from kohakuterrarium.browser.network.proxy import FilteringProxy
from kohakuterrarium.browser.options import BrowserOptions
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

STAGE_S = 5.0
PAGE_CLOSE_S = 2.0
PROBE_S = 1.0
Around = Callable[[], AbstractAsyncContextManager[Any]]


class Run:
    """The browser of ``program``, its proxy, and who works in it.

    Without a ``viewport`` it runs with windows, a new one only within ``around``.
    """

    def __init__(
        self,
        program: str,
        viewport: tuple[int, int] | None,
        around: Around = nullcontext,
    ) -> None:
        self.program = program
        self.viewport = viewport
        self.proxy = FilteringProxy(BrowserOptions().network_policy(reach=self.reach))
        self.around = around
        self.claim: ProfileClaim | None = None
        self.routing = Routing()
        self.leases: set[Lease] = set()
        # The windows a computer hand works in, which are nobody's tabs.
        self.windows: set[Any] = set()
        self.browser: BrowserDriver | None = None
        # What a session that joins has to know about it.
        self.notice = ""
        self._ended = False

    @property
    def shown(self) -> bool:
        """Whether it runs with windows."""
        return self.viewport is None

    def reach(self) -> Reach:
        """What its pages may open: the own servers only while they are open to all.

        One proxy serves every session, and it does not know whose request it sees.
        """
        closed = any(not lease.reach().own_servers for lease in self.leases)
        return replace(EVERYTHING, own_servers=not closed)

    def used(self) -> bool:
        return bool(self.leases or self.windows)

    def alive(self) -> bool:
        return (
            self.browser is not None
            and not self.routing.lost
            and self.browser.is_connected()
        )

    async def close_pages(self, pages: list[PageDriver]) -> None:
        """Close what a session left behind while others go on."""
        if self.alive():
            closing = [page.close(PAGE_CLOSE_S) for page in pages]
            await asyncio.gather(*closing, return_exceptions=True)

    async def end(self) -> list[dict]:
        """Close it, by force if need be; the logins that end with it."""
        if self._ended:
            return []
        self._ended = True
        browser, cookies = self.browser, []
        if browser is not None:
            if self.alive():
                cookies = await _within(browser.passing_cookies()) or []
            stages = browser.close_context, browser.close_browser, browser.stop
            if None in [await _within(_told(stage)) for stage in stages]:
                await browser.kill()
        await _within(self.proxy.close())
        if self.claim is not None:
            if self.claim.browser is None:
                self.claim.drop()
            forget_if_released(self.claim)
        return cookies


async def _told(stage: Callable[[], Awaitable[None]]) -> bool:
    await stage()
    return True


async def _within(work: Awaitable[Any]) -> Any:
    """What ``work`` gives, or ``None`` when it fails or takes too long."""
    try:
        return await asyncio.wait_for(work, STAGE_S)
    except Exception as exc:
        logger.debug("The kept browser: a step failed", error=type(exc).__name__)
        return None


class Lease:
    """The browser as one session sees it: its own pages of a running one."""

    def __init__(
        self,
        run: Run,
        sink: EventSink,
        viewport: tuple[int, int],
        over: Callable[["Lease"], Awaitable[None]],
        reach: ReachNow | None = None,
    ) -> None:
        self.run = run
        self.sink = sink
        self.reach = reach or (lambda: EVERYTHING)
        self._viewport = viewport
        self._tell_over = over
        self._over = asyncio.Event()
        run.leases.add(self)
        run.routing.join(sink)

    def pages(self) -> list[PageDriver]:
        return self.run.routing.pages_of(self.sink)

    def is_connected(self) -> bool:
        return not self._over.is_set() and self.run.alive()

    async def responsive(self, timeout: float) -> bool:
        return self.is_connected() and await self.run.browser.responsive(timeout)

    async def process_ids(self) -> list[int]:
        return await self.run.browser.process_ids()

    async def passing_cookies(self) -> list[dict]:
        return await self.run.browser.passing_cookies()

    async def new_page(self, timeout: float) -> PageDriver:
        """A new page of this session; one that comes too late is closed again."""
        opening = asyncio.ensure_future(self._open(timeout))
        try:
            return await asyncio.shield(opening)
        except asyncio.CancelledError:
            opening.add_done_callback(_close_late)
            raise

    async def _open(self, timeout: float) -> PageDriver:
        routing = self.run.routing
        routing.opening()
        try:
            page = await self._new_page(timeout)
            await self.fit(page)
            routing.give(page, self.sink)
            return page
        finally:
            routing.opened()

    async def _new_page(self, timeout: float) -> PageDriver:
        if not self.run.shown:
            return await self.run.browser.new_page(timeout)
        # beside the windows, and not as a tab in one of them
        async with self.run.around():
            return await self.run.browser.new_window(None, timeout)

    async def fit(self, page: PageDriver) -> None:
        """Give ``page`` the size this session asked for."""
        if self._viewport != self.run.viewport:
            await page.set_viewport(self._viewport)

    async def close_context(self) -> None:
        """Close this session's pages; the browser goes with the last session."""
        if not self._over.is_set():
            self._over.set()
            await self._tell_over(self)

    async def close_browser(self) -> None:
        """The browser is not this session's to close."""

    async def stop(self) -> None:
        """What drives the browser is not this session's to stop."""

    def kill(self) -> Awaitable[None]:
        return asyncio.ensure_future(self._kill())

    async def _kill(self) -> None:
        """End the session's part, and the browser when it is stuck for everybody."""
        browser = self.run.browser
        if browser is not None and not await browser.responsive(PROBE_S):
            await browser.kill()
        self._over.set()
        await self._tell_over(self)

    def exited(self) -> bool:
        return self._over.is_set()

    async def over_within(self, seconds: float) -> bool:
        """Wait for the session to have left, up to ``seconds``."""
        try:
            await asyncio.wait_for(self._over.wait(), seconds)
        except asyncio.TimeoutError:
            return False
        return True


_closing: set[asyncio.Future] = set()


def _close_late(opening: asyncio.Future) -> None:
    if opening.cancelled() or opening.exception() is not None:
        return
    closing = asyncio.ensure_future(opening.result().close(PAGE_CLOSE_S))
    _closing.add(closing)
    closing.add_done_callback(_closed)


def _closed(closing: asyncio.Future) -> None:
    _closing.discard(closing)
    if not closing.cancelled() and closing.exception() is not None:
        logger.debug("A late page did not close", error=str(closing.exception()))
