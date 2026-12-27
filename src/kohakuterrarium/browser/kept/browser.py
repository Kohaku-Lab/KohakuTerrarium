"""The kept browser of an account: started once, shared, and opened for the user."""

import asyncio
import time
import weakref
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager, nullcontext
from pathlib import Path
from typing import Any

from kohakuterrarium.browser.driver.launch import (
    LAUNCH_TIMEOUT_S,
    NETWORK_ARGS,
    Candidate,
    LaunchPlan,
)
from kohakuterrarium.browser.driver.processes import kill_tree
from kohakuterrarium.browser.driver.profiles import claim_profile
from kohakuterrarium.browser.driver.protocol import Driver, EventSink, PageDriver
from kohakuterrarium.browser.errors import BrowserError, BrowserUnavailableError
from kohakuterrarium.browser.kept.beside import Beside, ended
from kohakuterrarium.browser.kept.folder import (
    Holder,
    KeptFolder,
    folder_of,
    is_open,
)
from kohakuterrarium.browser.kept.run import Lease, Run, within
from kohakuterrarium.browser.kept.shown import Bounds, KeptWindow
from kohakuterrarium.browser.kept.window import Window, open_window
from kohakuterrarium.browser.network.policy import ReachNow
from kohakuterrarium.browser.program.here import CHROMIUM, NAMES, PROGRAM
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)
Around = Callable[[], AbstractAsyncContextManager[Any]]

SIGNING_IN = (
    "the user is signing in to websites in the browser right now; "
    "try again when they are done"
)
OTHER_PROGRAM = (
    "The browser is {} now. The user's logins were made in {} and do not count in it, "
    "until the user signs in again in Settings > Computer and browser."
)
STILL_OPEN = (
    "a browser window with the kept logins is still open on this computer; "
    "it has to be closed first"
)

# How long a browser of an ended run may take to end by itself, and once it is told to.
LINGER_S = 3.0
LINGER_POLL_S = 0.1
WINDOW_TIMEOUT_S = 15.0
# How often a login in a window is carried to the sessions, and the reverse.
EVEN_OUT_S = 3.0


class KeptElsewhereError(BrowserUnavailableError):
    """Another KohakuTerrarium has the kept logins open; one browser at a time can."""


class KeptBrowser:
    """The kept logins of one account and the browser that runs on them.

    While that one shows windows, sessions work in another one beside it, as a page in
    a window comes to the front of the desktop when it is clicked.
    """

    def __init__(self, root: Path, driver: Driver, programs: Any = PROGRAM) -> None:
        self.folder = KeptFolder(root)
        self._driver = driver
        self._programs = programs
        self._lock = FileLock(self.folder.lock)
        # one start or end at a time
        self._turn = asyncio.Lock()
        self._run: Run | None = None
        self._beside: Beside | None = None
        self._window: Window | None = None
        # Logins that a browser forgets when it closes, kept while this process runs.
        self._passing: dict[str, list[dict]] = {}
        self._work: set[asyncio.Task] = set()
        # the websites the user signed in to on a page of KohakuTerrarium, in this run
        self.signed_in_to: set[str] = set()
        # how many such pages are open, or still see a login through
        self.signing_in_here = 0

    @property
    def signing_in(self) -> bool:
        return self._window is not None and self._window.open()

    @property
    def running(self) -> bool:
        return self._run is not None and self._run.alive()

    @property
    def _showing(self) -> bool:
        return self.running and self._run.shown

    # ── for sessions ─────────────────────────────────────────────────

    async def lease(
        self, plan: LaunchPlan, sink: EventSink, reach: ReachNow | None = None
    ) -> tuple[Lease, Run]:
        """A part in the running browser, which is started when none runs."""
        joining = self._keep(self._join(plan, sink, reach))
        try:
            return await asyncio.shield(joining)
        except asyncio.CancelledError:
            joining.add_done_callback(self._give_back)
            raise

    def _give_back(self, joining: asyncio.Task) -> None:
        if not joining.cancelled() and joining.exception() is None:
            self._keep(joining.result()[0].close_context())

    async def _join(
        self, plan: LaunchPlan, sink: EventSink, reach: ReachNow | None
    ) -> tuple[Lease, Run]:
        async with self._turn:
            if self.signing_in:
                raise BrowserUnavailableError(SIGNING_IN)
            run = await self._for_sessions(plan)
            lease = Lease(run, sink, plan.viewport, self._left, reach)
            if not run.reach().own_servers:
                await run.proxy.rejudge()
            if len(run.leases) == 1:
                for page in run.routing.unowned():
                    run.routing.give(page, sink)
            return lease, run

    async def _for_sessions(self, plan: LaunchPlan) -> Run:
        """The browser without windows, started when there is none; needs the turn."""
        if self._beside is not None and self._beside.run.alive():
            if self._showing:
                await within(self._beside.logins.even_out(self._run.browser))
            return self._beside.run
        await self._end_beside()
        if self._showing:
            self._beside = await self._start_beside(plan)
            self._keep(self._stay_even(self._beside))
            return self._beside.run
        if not self.running:
            await self._end()
            self._run = await self._start(plan.viewport, plan.timeout_s)
        return self._run

    async def _left(self, lease: Lease) -> None:
        run, pages = lease.run, lease.pages()
        run.leases.discard(lease)
        run.routing.forget(lease.sink)
        if run.used():
            await run.close_pages(pages)
        else:
            await asyncio.shield(self._keep(self._end_unused(run, pages)))

    async def _end_unused(self, run: Run, pages: list[PageDriver]) -> None:
        """Close the browser, or only ``pages`` when somebody came meanwhile."""
        async with self._turn:
            if run.used():
                await run.close_pages(pages)
            elif self._run is run:
                await self._end()
            elif self._beside is not None and self._beside.run is run:
                await self._end_beside()

    # ── beside the windows ───────────────────────────────────────────

    async def _start_beside(self, plan: LaunchPlan) -> Beside:
        """A browser of the same program without windows, with the logins of the kept one."""
        program, path = self._program()
        run = Run(program, plan.viewport)
        try:
            await self._launch(run, path, None, plan.timeout_s, None)
            beside = Beside(run)
            await beside.logins.begin(self._run.browser)
        except BaseException:
            await run.end()
            raise
        return beside

    async def _stay_even(self, beside: Beside) -> None:
        """Keep the logins of both browsers alike while both run."""
        while self._beside is beside:
            await asyncio.sleep(EVEN_OUT_S)
            async with self._turn:
                if self._beside is beside and beside.run.alive() and self._showing:
                    await within(beside.logins.even_out(self._run.browser))

    async def _end_beside(self) -> None:
        """Close the browser beside, after what was signed in to there is kept; needs the turn."""
        beside, self._beside = self._beside, None
        if beside is None:
            return
        try:
            if beside.run.alive():
                await self._keep_logins_of(beside)
        except BrowserError as exc:
            logger.warning("Logins of a session were not kept", error=str(exc))
        finally:
            await beside.run.end()

    async def _keep_logins_of(self, beside: Beside) -> None:
        if self.running:
            await within(beside.logins.even_out(self._run.browser))
        elif await within(beside.logins.owed()):
            await self._end()
            self._run = await self._start(beside.run.viewport, LAUNCH_TIMEOUT_S)
            await within(beside.logins.catch_up(self._run.browser))
            await self._end()

    # ── for a hand at the screen ─────────────────────────────────────

    async def open_window(
        self,
        address: str = "",
        bounds: Bounds | None = None,
        around: Around = nullcontext,
        downloads: Path | None = None,
        fresh: bool = False,
    ) -> KeptWindow:
        """A window on this computer's desktop, with the kept logins or ``fresh``.

        A browser that runs without windows on the logins ends for it; the sessions in it
        are told, and go on in one beside it. The window opens within ``around``.
        """
        opens = self._open_fresh if fresh else self._open_kept
        opening = self._keep(opens(address, bounds, around, downloads))
        try:
            return await asyncio.shield(opening)
        except asyncio.CancelledError:
            opening.add_done_callback(self._close_late)
            raise

    def _close_late(self, opening: asyncio.Task) -> None:
        if not opening.cancelled() and opening.exception() is None:
            self._keep(opening.result().close())

    async def _open_kept(
        self,
        address: str,
        bounds: Bounds | None,
        around: Around,
        downloads: Path | None,
    ) -> KeptWindow:
        async with self._turn:
            if self.signing_in:
                raise BrowserUnavailableError(SIGNING_IN)
            if self._showing:
                async with around():
                    return await self._show(self._run, address, bounds, downloads)
            await self._close_kept()
            async with around():
                run = self._run = await self._start(None, LAUNCH_TIMEOUT_S, bounds)
                if self._beside is not None:
                    await within(self._beside.logins.catch_up(run.browser))
                return await self._show(run, address, bounds, downloads)

    async def _show(
        self,
        run: Run,
        address: str,
        bounds: Bounds | None,
        downloads: Path | None,
    ) -> KeptWindow:
        """Give the first page, or a new one, to a window in ``run``."""
        first = [] if run.used() else run.routing.unowned()
        window = KeptWindow(run, self._shut, downloads)
        try:
            if not first:
                run.routing.opening()
                try:
                    page = await run.browser.new_window(WINDOW_TIMEOUT_S)
                    run.routing.give(page, window)
                finally:
                    run.routing.opened()
            for page in first:
                run.routing.give(page, window)
            await window.show(address, bounds)
        except BaseException:
            pages = run.routing.pages_of(window)
            run.windows.discard(window)
            run.routing.forget(window)
            if run.used():
                await run.close_pages(pages)
            else:
                await self._finish(run)
            raise
        return window

    async def _open_fresh(
        self,
        address: str,
        bounds: Bounds | None,
        around: Around,
        downloads: Path | None,
    ) -> KeptWindow:
        """A window of a browser of its own, which starts empty and leaves nothing."""
        program, path = self._program()
        run = Run(program, None)
        async with around():
            try:
                await self._launch(run, path, None, LAUNCH_TIMEOUT_S, bounds)
            except BaseException:
                await run.end()
                raise
            return await self._show(run, address, bounds, downloads)

    async def _shut(self, window: KeptWindow) -> None:
        run = window.run
        run.windows.discard(window)
        run.routing.forget(window)
        if not run.used():
            await asyncio.shield(self._keep(self._end_shown(run)))

    async def _end_shown(self, run: Run) -> None:
        async with self._turn:
            if not run.used():
                await self._finish(run)

    async def _finish(self, run: Run) -> None:
        """End ``run``, whether it is the shared one or a fresh one; needs the turn."""
        if self._run is run:
            await self._end()
        else:
            await run.end()

    # ── start and end ────────────────────────────────────────────────

    def _program(self) -> tuple[str, Path]:
        program = self.folder.program(self._programs.usable())
        path = self._programs.path_of(program) if program else None
        if path is None:
            raise BrowserUnavailableError("no browser was found on this computer")
        return program, path

    async def _start(
        self,
        viewport: tuple[int, int] | None,
        timeout_s: float,
        bounds: Bounds | None = None,
    ) -> Run:
        """Start the browser on the kept logins, with windows without ``viewport``."""
        program, path = self._program()
        profile = self.folder.profile(program)
        await self._take_folder(profile)
        run = Run(program, viewport)
        try:
            run.claim = await claim_profile(str(profile))
            await self._launch(run, path, profile, timeout_s, bounds)
            run.claim.held_by(run.browser)
            pids = await run.browser.process_ids()
            if pids:
                self.folder.note_holder(pids[0], program)
            await self._give_passing(run)
            before = self.folder.chosen()
            if before != program and before in self.folder.with_logins():
                names = NAMES[program], NAMES.get(before, before)
                run.notice = OTHER_PROGRAM.format(*names)
            self.folder.choose(program)
        except BaseException:
            await run.end()
            self._lock.release()
            raise
        return run

    async def _give_passing(self, run: Run) -> None:
        """Give it the logins that last until a browser closes.

        A browser that did not close in order brings its own back; at the first start they
        are those of an ended KohakuTerrarium and are over.
        """
        if run.program not in self._passing:
            left = await run.browser.passing_cookies()
            await run.browser.set_cookies([ended(cookie) for cookie in left])
            self._passing[run.program] = []
        await run.browser.add_cookies(self._passing[run.program])

    async def _launch(
        self,
        run: Run,
        path: Path,
        profile: Path | None,
        timeout_s: float,
        bounds: Bounds | None,
    ) -> None:
        await run.proxy.start()
        place = ()
        if bounds is not None:
            left, top, width, height = bounds
            place = f"--window-position={left},{top}", f"--window-size={width},{height}"
        run.browser = await self._driver.launch(
            LaunchPlan(
                candidates=(Candidate(run.program, executable_path=str(path)),),
                headless=not run.shown,
                args=(*NETWORK_ARGS, *place),
                proxy_server=run.proxy.url,
                viewport=run.viewport,
                profile_dir=None if profile is None else str(profile),
                timeout_s=timeout_s,
            ),
            run.routing,
        )

    async def _take_folder(self, *profiles: Path) -> None:
        """Be the one who uses the folder; ends a browser that an ended run left."""
        try:
            self._lock.acquire()
        except FileLockBusy as exc:
            raise KeptElsewhereError(
                "another KohakuTerrarium on this computer has the kept logins open"
            ) from exc
        try:
            holder = self.folder.holder()
            if holder is not None and holder.window:
                raise BrowserUnavailableError(SIGNING_IN)
            for profile in profiles:
                if not await _free(profile, holder):
                    raise BrowserUnavailableError(STILL_OPEN)
        except BaseException:
            self._lock.release()
            self.look_for_window()
            raise

    async def _end(self) -> None:
        """Close the running browser, whoever uses it; needs the turn."""
        run, self._run = self._run, None
        if run is None:
            return
        alive = run.alive()
        if alive and run.shown and self._beside is not None:
            await within(self._beside.logins.even_out(run.browser))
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
            program, path = self._program()
            profile = self.folder.profile(program)
            await self._take_folder(profile)
            try:
                self._window = await open_window(
                    path, profile, program == CHROMIUM, page
                )
            except BaseException:
                self._lock.release()
                raise
            self.folder.note_holder(self._window.pid, program, window=True)
            self.folder.choose(program)
            self._keep(self._watch(self._window))
            return self._window

    def look_for_window(self) -> None:
        """Take over a window that is still open from an earlier run."""
        holder = self.folder.holder()
        if self._window is not None or holder is None or not holder.window:
            return
        try:
            self._lock.acquire()
        except FileLockBusy:
            return
        self._window = Window(holder)
        self._keep(self._watch(self._window))

    async def use(self, program: str) -> None:
        """Take ``program`` from now on; the logins of the others stay and do not count."""
        if program not in self._programs.usable():
            raise BrowserUnavailableError("that browser is not on this computer")
        await self.close()
        if program != self.folder.chosen():
            self.signed_in_to.clear()
        self.folder.choose(program)

    async def _watch(self, window: Window) -> None:
        await window.closed()
        async with self._turn:
            if self._window is window:
                self._window = None
                # a browser that started since the window closed has the folder
                if self._run is None:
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
            self.signed_in_to.clear()
            self._window = None
            self._lock.release()
            profiles = map(self.folder.profile, self.folder.with_logins())
            await self._take_folder(*profiles)
            try:
                await asyncio.to_thread(self.folder.empty)
            except OSError as exc:
                raise BrowserUnavailableError(STILL_OPEN) from exc
            finally:
                self._lock.release()

    async def _close_for_user(self) -> None:
        beside = self._beside
        await self._end_beside()
        if beside is not None:
            beside.run.routing.disconnected()
        await self._close_kept()

    async def _close_kept(self) -> None:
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


async def _free(profile: Path, holder: Holder | None) -> bool:
    """Whether nothing has ``profile`` open any more; ends ``holder`` when it lingers."""
    for ends_it in (False, True):
        if ends_it and holder is not None:
            # Its id may be the one of another program by now.
            if await asyncio.to_thread(holder.running):
                await asyncio.to_thread(kill_tree, holder.pid)
        until = time.monotonic() + LINGER_S
        while await asyncio.to_thread(is_open, profile):
            if time.monotonic() >= until:
                break
            await asyncio.sleep(LINGER_POLL_S)
        else:
            return True
    return False


_browsers: weakref.WeakKeyDictionary[Any, dict[Path, KeptBrowser]] = (
    weakref.WeakKeyDictionary()
)


def kept_browser(account_dir: str | Path | None, driver: Driver) -> KeptBrowser:
    """The kept browser of an account in this process; ``driver`` starts it."""
    root = folder_of(account_dir)
    known = _browsers.setdefault(asyncio.get_running_loop(), {})
    if root not in known:
        known[root] = KeptBrowser(root, driver)
        known[root].look_for_window()
    return known[root]
