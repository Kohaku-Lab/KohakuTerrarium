"""The kept browser of an account: started once, shared, and opened for the user."""

import asyncio
import weakref
from collections.abc import Awaitable
from pathlib import Path
from typing import Any

from kohakuterrarium.browser.errors import BrowserUnavailableError
from kohakuterrarium.browser.kept.folder import KeptFolder, folder_of, is_open
from kohakuterrarium.browser.kept.run import Lease, Run
from kohakuterrarium.browser.kept.window import Window, open_window
from kohakuterrarium.browser.launch import NETWORK_ARGS, Candidate, LaunchPlan
from kohakuterrarium.browser.options import BrowserOptions
from kohakuterrarium.browser.profiles import claim_profile
from kohakuterrarium.browser.program.here import CHROMIUM, PROGRAM
from kohakuterrarium.browser.protocol import Driver, EventSink, PageDriver
from kohakuterrarium.browser.proxy import FilteringProxy
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy

SIGNING_IN = (
    "the user is signing in to websites in the browser right now; "
    "try again when they are done"
)
STILL_OPEN = (
    "a browser window with the kept logins is still open on this computer; "
    "it has to be closed first"
)


class KeptElsewhereError(BrowserUnavailableError):
    """Another KohakuTerrarium has the kept logins open; one browser at a time can."""


class KeptBrowser:
    """The kept logins of one account and the one browser that runs on them."""

    def __init__(self, root: Path, driver: Driver, programs: Any = PROGRAM) -> None:
        self.folder = KeptFolder(root)
        self._driver = driver
        self._programs = programs
        self._lock = FileLock(self.folder.lock)
        # one start or end at a time
        self._turn = asyncio.Lock()
        self._run: Run | None = None
        self._window: Window | None = None
        # Logins that a browser forgets when it closes, kept while this process runs.
        self._passing: dict[str, list[dict]] = {}
        self._work: set[asyncio.Task] = set()

    @property
    def signing_in(self) -> bool:
        return self._window is not None and self._window.open()

    @property
    def running(self) -> bool:
        return self._run is not None and self._run.alive()

    # ── for sessions ─────────────────────────────────────────────────

    async def lease(self, plan: LaunchPlan, sink: EventSink) -> tuple[Lease, Run]:
        """A part in the running browser, which is started when none runs."""
        joining = self._keep(self._join(plan, sink))
        try:
            return await asyncio.shield(joining)
        except asyncio.CancelledError:
            joining.add_done_callback(self._give_back)
            raise

    def _give_back(self, joining: asyncio.Task) -> None:
        if not joining.cancelled() and joining.exception() is None:
            self._keep(joining.result()[0].close_context())

    async def _join(self, plan: LaunchPlan, sink: EventSink) -> tuple[Lease, Run]:
        async with self._turn:
            if self.signing_in:
                raise BrowserUnavailableError(SIGNING_IN)
            if not self.running:
                await self._end()
                self._run = await self._start(plan)
            run = self._run
            lease = Lease(run, sink, plan.viewport, self._left)
            if len(run.leases) == 1:
                for page in run.routing.unowned():
                    run.routing.give(page, sink)
            return lease, run

    async def _left(self, lease: Lease) -> None:
        run, pages = lease.run, lease.pages()
        run.leases.discard(lease)
        run.routing.forget(lease.sink)
        if run.leases:
            await run.close_pages(pages)
        else:
            await asyncio.shield(self._keep(self._end_unused(run, pages)))

    async def _end_unused(self, run: Run, pages: list[PageDriver]) -> None:
        """Close the browser, or only ``pages`` when another session came meanwhile."""
        async with self._turn:
            if run.leases:
                await run.close_pages(pages)
            elif self._run is run:
                await self._end()

    async def _start(self, plan: LaunchPlan) -> Run:
        program = self.folder.program(self._programs.usable())
        path = self._programs.path_of(program) if program else None
        if path is None:
            raise BrowserUnavailableError("no browser was found on this computer")
        profile = self.folder.profile(program)
        self._take_folder()
        proxy = FilteringProxy(BrowserOptions().network_policy())
        run = Run(program, plan.viewport, proxy)
        try:
            if is_open(profile):
                raise BrowserUnavailableError(STILL_OPEN)
            run.claim = await claim_profile(str(profile))
            await run.proxy.start()
            run.browser = await self._driver.launch(
                LaunchPlan(
                    candidates=(Candidate(program, executable_path=str(path)),),
                    headless=plan.headless,
                    args=NETWORK_ARGS,
                    proxy_server=run.proxy.url,
                    viewport=plan.viewport,
                    profile_dir=str(profile),
                    timeout_s=plan.timeout_s,
                ),
                run.routing,
            )
            run.claim.held_by(run.browser)
            await run.browser.add_cookies(self._passing.get(program, []))
        except BaseException:
            await run.end()
            self._lock.release()
            raise
        return run

    def _take_folder(self) -> None:
        try:
            self._lock.acquire()
        except FileLockBusy as exc:
            raise KeptElsewhereError(
                "another KohakuTerrarium on this computer has the kept logins open"
            ) from exc

    async def _end(self) -> None:
        """Close the running browser, whoever uses it; needs the turn."""
        run, self._run = self._run, None
        if run is None:
            return
        alive = run.alive()
        cookies = await run.end()
        if alive:
            self._passing[run.program] = cookies
        self._lock.release()

    # ── for the user ─────────────────────────────────────────────────

    async def sign_in(self, page: str = "") -> Window:
        """Open a plain window on the kept logins; the running browser closes first."""
        async with self._turn:
            if self.signing_in:
                return self._window
            await self._close_for_user()
            program = self.folder.program(self._programs.usable())
            path = self._programs.path_of(program) if program else None
            if path is None:
                raise BrowserUnavailableError("no browser was found on this computer")
            profile = self.folder.profile(program)
            if is_open(profile):
                raise BrowserUnavailableError(STILL_OPEN)
            self._take_folder()
            try:
                self._window = await open_window(
                    path, profile, program == CHROMIUM, page
                )
            except BaseException:
                self._lock.release()
                raise
            self._keep(self._watch(self._window))
            return self._window

    async def _watch(self, window: Window) -> None:
        await window.closed()
        async with self._turn:
            if self._window is window:
                self._window = None
                self._lock.release()

    async def close(self) -> None:
        """Close the running browser and the window, whoever uses them."""
        await self.close_window()
        async with self._turn:
            await self._close_for_user()

    async def close_window(self) -> None:
        """Close the window the user signed in with."""
        if self._window is not None:
            await self._window.close()

    async def empty(self) -> None:
        """Forget every login; a browser that runs on them closes first."""
        await self.close_window()
        async with self._turn:
            await self._close_for_user()
            self._passing.clear()
            self._window = None
            self._lock.release()
            self._take_folder()
            try:
                await asyncio.to_thread(self.folder.empty)
            except OSError as exc:
                raise BrowserUnavailableError(STILL_OPEN) from exc
            finally:
                self._lock.release()

    async def _close_for_user(self) -> None:
        run = self._run
        await self._end()
        if run is not None:
            run.routing.disconnected()

    def _keep(self, work: Awaitable[Any]) -> asyncio.Task:
        """Run ``work`` to its end whatever becomes of who asked for it."""
        task = asyncio.ensure_future(work)
        self._work.add(task)
        task.add_done_callback(self._work.discard)
        return task


_browsers: weakref.WeakKeyDictionary[Any, dict[Path, KeptBrowser]] = (
    weakref.WeakKeyDictionary()
)


def kept_browser(account_dir: str | Path | None, driver: Driver) -> KeptBrowser:
    """The kept browser of an account in this process; ``driver`` starts it."""
    root = folder_of(account_dir)
    known = _browsers.setdefault(asyncio.get_running_loop(), {})
    if root not in known:
        known[root] = KeptBrowser(root, driver)
    return known[root]
