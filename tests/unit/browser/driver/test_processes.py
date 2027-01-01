"""Ending the processes of a browser, and knowing that they ended.

Real processes stand in for Chromium and Playwright's driver. A process id that
may have been given to another process is never killed.
"""

import asyncio
import os
import signal
import subprocess
import sys
import threading
from types import SimpleNamespace

import pytest

from kohakuterrarium.browser.driver import playwright as driver_module
from kohakuterrarium.browser.driver import processes as processes_module
from kohakuterrarium.browser.driver.playwright import (
    PlaywrightBrowser,
    PlaywrightDriver,
)
from kohakuterrarium.browser.driver.processes import BrowserProcesses, kill_tree
from kohakuterrarium.browser.errors import BrowserUnavailableError
from tests.helpers.browser.site import process_alive
from tests.helpers.waiting import wait_until

SLEEP = "import time; time.sleep(60)"
PARENT = (
    "import subprocess, sys, time\n"
    f"child = subprocess.Popen([sys.executable, '-c', {SLEEP!r}])\n"
    "print(child.pid, flush=True)\n"
    "time.sleep(60)\n"
)
# No system gives a process so high a number.
NO_PROCESS = 2**30
KILLED = 1 if sys.platform == "win32" else -signal.SIGKILL
POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="POSIX processes")
LINUX_ONLY = pytest.mark.skipif(
    not sys.platform.startswith("linux"), reason="Linux /proc"
)


@pytest.fixture
def spawn():
    """Starts processes, each the leader of a group of its own; ends them after the test."""
    started: list[subprocess.Popen] = []

    def start(code: str = SLEEP, **extra) -> subprocess.Popen:
        if sys.platform != "win32":
            extra.setdefault("start_new_session", True)
        process = subprocess.Popen(
            [sys.executable, "-c", code], stdout=subprocess.PIPE, text=True, **extra
        )
        started.append(process)
        return process

    yield start
    for process in started:
        if process.poll() is None:
            process.kill()
        process.wait(30)
        process.stdout.close()


@pytest.fixture
def tree(spawn):
    """``(parent, child pid)`` of a process that started another."""
    parent = spawn(PARENT)
    child = int(parent.stdout.readline())
    yield parent, child
    if process_alive(child):
        kill_tree(child)


@pytest.fixture
def no_hold(monkeypatch):
    """An operating system that gives no handle or pidfd on a process."""
    monkeypatch.setattr(processes_module, "_hold", lambda pid: None)


@pytest.fixture
def like_macos(monkeypatch):
    """An operating system that names a process by the time it began."""
    monkeypatch.setattr(processes_module, "_HAS_HOLDS", False)
    monkeypatch.setattr(processes_module, "_hold", lambda pid: None)


async def ended(*pids: int) -> None:
    await wait_until(
        lambda: not any(map(process_alive, pids)), what=f"the end of {pids}"
    )


class TestBrowserProcesses:
    @pytest.mark.parametrize("how", ["by_id", "held", "root_ended_before"])
    async def test_a_kill_ends_the_whole_tree(self, tree, how):
        parent, child = tree
        if how == "by_id":
            kill_tree(parent.pid)
        else:
            processes = BrowserProcesses([parent.pid, child])
            if how == "root_ended_before":
                parent.kill()
                parent.wait(30)
            assert processes.running()
            processes.kill()
        await ended(parent.pid, child)
        assert parent.wait(30) == KILLED
        assert how == "by_id" or not processes.running()

    @POSIX_ONLY
    @pytest.mark.usefixtures("like_macos")
    async def test_without_holds_the_helpers_of_an_ended_browser_end_too(self, tree):
        parent, child = tree
        processes = BrowserProcesses([parent.pid, child])
        parent.kill()
        await ended(parent.pid)
        assert processes.running()
        processes.kill()
        await ended(child)
        # Nobody has reaped the browser yet.
        assert not processes.running()

    @POSIX_ONLY
    def test_one_that_is_reaped_while_it_is_looked_at_has_ended(
        self, spawn, monkeypatch
    ):
        browser = spawn()
        processes = BrowserProcesses([browser.pid])
        look = processes_module._awaiting_reaping

        def reaped_meanwhile(pid):
            browser.wait(30)
            return look(pid)

        monkeypatch.setattr(processes_module, "_awaiting_reaping", reaped_meanwhile)
        browser.kill()
        assert not processes.running()

    async def test_it_runs_until_the_last_held_process_ended(self, tree):
        parent, child = tree
        processes = BrowserProcesses([parent.pid, child])
        parent.kill()
        parent.wait(30)
        assert processes.running()
        kill_tree(child)
        await wait_until(lambda: not processes.running())

    @pytest.mark.parametrize("why", ["released", "root_ended", "killed_before"])
    def test_an_id_that_may_belong_to_another_process_is_not_killed(
        self, spawn, monkeypatch, why
    ):
        process, killed = spawn(), []
        processes = BrowserProcesses([process.pid])
        if why == "released":
            processes.release()
        elif why == "root_ended":
            process.kill()
            process.wait(30)
        else:
            processes.kill()
            process.wait(30)
        monkeypatch.setattr(processes_module, "kill_tree", killed.append)
        processes.kill()
        assert killed == []
        assert why != "released" or process.poll() is None

    @POSIX_ONLY
    @pytest.mark.parametrize("system", ["no_hold", "like_macos"])
    def test_a_later_process_with_the_id_of_the_browser_keeps_its_group(
        self, spawn, monkeypatch, request, system
    ):
        """Without a hold only the time a process began tells the two apart."""
        request.getfixturevalue(system)
        later = spawn()
        began = processes_module.identity(later.pid)
        with monkeypatch.context() as earlier:
            earlier.setattr(processes_module, "identity", lambda _pid: f"not {began}")
            earlier.setattr(processes_module, "_ask_ps", lambda _pids: {})
            processes = BrowserProcesses([later.pid])
        processes.kill()
        with pytest.raises(subprocess.TimeoutExpired):
            later.wait(0.3)
        same = BrowserProcesses([later.pid])
        same.kill()
        assert later.wait(30) == KILLED

    @pytest.mark.usefixtures("no_hold")
    def test_a_process_without_a_hold_counts_as_running_while_it_exists(self, spawn):
        process = spawn()
        processes = BrowserProcesses([process.pid])
        assert processes.running()
        process.kill()
        process.wait(30)
        assert not processes.running()

    def test_a_release_during_a_kill_gives_the_holds_back_after_it(
        self, spawn, monkeypatch
    ):
        process, dropped = spawn(), []
        entered, proceed = threading.Event(), threading.Event()
        real_kill, real_drop = processes_module.kill_tree, processes_module._drop

        def slow(pid: int) -> None:
            entered.set()
            proceed.wait(30)
            real_kill(pid)

        monkeypatch.setattr(processes_module, "kill_tree", slow)
        monkeypatch.setattr(
            processes_module, "_drop", lambda h: (dropped.append(h), real_drop(h))
        )
        processes = BrowserProcesses([process.pid])
        killer = threading.Thread(target=processes.kill)
        killer.start()
        assert entered.wait(30)
        processes.release()
        assert dropped == [] and not processes.running()
        proceed.set()
        killer.join(30)
        assert len(dropped) == 1 and process.wait(30) == KILLED

    def test_no_process_and_an_ended_one_are_harmless(self, spawn):
        done = spawn("pass")
        done.wait(30)
        for pid in (done.pid, 0, -1):
            kill_tree(pid)
        nothing = BrowserProcesses([])
        nothing.kill()
        nothing.release()
        nothing.release()

    @POSIX_ONLY
    def test_a_process_that_leads_no_group_is_killed_without_its_group(self, spawn):
        leader = spawn(start_new_session=False, preexec_fn=lambda: os.setpgid(0, 0))
        member = spawn(
            start_new_session=False, preexec_fn=lambda: os.setpgid(0, leader.pid)
        )
        assert os.getpgid(member.pid) == leader.pid
        kill_tree(member.pid)
        assert member.wait(30) == -signal.SIGKILL
        assert leader.poll() is None

    @LINUX_ONLY
    @pytest.mark.parametrize("pidfd", [True, False])
    async def test_a_process_that_only_waits_to_be_reaped_no_longer_runs(
        self, spawn, monkeypatch, pidfd
    ):
        if pidfd and not hasattr(os, "pidfd_open"):
            pytest.skip("this Python has no os.pidfd_open")
        if not pidfd:
            monkeypatch.setattr(processes_module, "_hold", lambda pid: None)
        process = spawn()
        processes = BrowserProcesses([process.pid])
        os.kill(process.pid, signal.SIGKILL)
        await wait_until(lambda: not processes.running())
        await ended(process.pid)
        waiting = os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOWAIT)
        assert waiting.si_pid == process.pid, "it was reaped before judging"


class Error(Exception):
    """Playwright's error, as far as the driver sees it."""


class Cdp:
    """A browser's CDP session that lists ``pids``, the browser process last."""

    def __init__(self, pids) -> None:
        kinds = ["renderer"] * (len(pids) - 1) + ["browser"]
        self.info = [{"type": t, "id": p} for t, p in zip(kinds, reversed(pids))]

    async def send(self, method: str) -> dict:
        return {"processInfo": self.info}

    async def detach(self) -> None:
        pass


async def no_script(_script: str) -> None:
    pass


async def nothing() -> None:
    pass


async def launched(*pids: int, driver=None, persistent=False, layout="_client"):
    """A launched browser whose processes are ``pids``, started by the process ``driver``."""

    async def session():
        if not pids:
            raise Error("no CDP")
        return Cdp(pids)

    browser = SimpleNamespace(
        is_connected=lambda: True, new_browser_cdp_session=session, close=nothing
    )
    context = SimpleNamespace(browser=browser, close=nothing)
    transport = SimpleNamespace(_transport=SimpleNamespace(_proc=driver))
    handle = PlaywrightBrowser(
        SimpleNamespace(Error=Error, TimeoutError=TimeoutError),
        SimpleNamespace(**{layout: transport}),
        SimpleNamespace(stop=nothing),
        None if persistent else browser,
        context,
    )
    await handle.record_processes(5.0)
    return handle


def driver_process(
    pid: int = NO_PROCESS, returncode: int | None = None, kill=lambda: None
):
    return SimpleNamespace(pid=pid, returncode=returncode, kill=kill)


class TestKill:
    @pytest.mark.parametrize("persistent", [True, False])
    async def test_it_ends_the_browser_and_the_driver_after_a_clean_stop_too(
        self, tree, spawn, persistent
    ):
        (browser, helper), driver = tree, spawn()
        handle = await launched(
            browser.pid,
            helper,
            driver=driver_process(driver.pid, kill=driver.kill),
            persistent=persistent,
        )
        assert await handle.process_ids() == [browser.pid, helper]
        await handle.stop()
        assert not handle.exited()
        await handle.kill()
        await ended(browser.pid, helper, driver.pid)
        assert handle.exited()

    async def test_a_failed_read_of_the_processes_keeps_those_known(self, spawn):
        browser = spawn()
        handle = await launched(browser.pid)

        async def broken():
            raise RuntimeError("no CDP")

        handle._browser.new_browser_cdp_session = broken
        await handle.record_processes(5.0)
        await handle.kill()
        await ended(browser.pid)

    @pytest.mark.usefixtures("no_hold")
    async def test_a_driver_without_a_hold_is_ended_on_the_loop(self, spawn):
        process, killed_on = spawn(), []
        driver = driver_process(
            process.pid, kill=lambda: killed_on.append(threading.current_thread())
        )
        await (await launched(driver=driver)).kill()
        assert killed_on == [threading.current_thread()]

    async def test_it_leaves_the_loop_free_and_a_cancel_or_second_call_joins_it(
        self, spawn, monkeypatch
    ):
        browser, killed, freed = spawn(), [], []
        entered, proceed = threading.Event(), threading.Event()
        real = processes_module.kill_tree

        def slow(pid: int) -> None:
            killed.append(pid)
            entered.set()
            freed.append(proceed.wait(30))
            real(pid)

        monkeypatch.setattr(processes_module, "kill_tree", slow)
        handle = await launched(browser.pid)
        first = asyncio.ensure_future(handle.kill())
        await wait_until(entered.is_set)
        first.cancel()
        second = asyncio.ensure_future(handle.kill())
        await asyncio.wait({second}, timeout=0.05)
        assert not second.done()
        proceed.set()
        await asyncio.wait_for(second, 30)
        await ended(browser.pid)
        assert freed == [True], "the loop stood still while the kill ran"
        assert killed == [browser.pid]

    async def test_it_works_without_a_running_loop(self, spawn):
        browser = spawn()
        handle = await launched(browser.pid)
        await asyncio.to_thread(handle.kill)
        await ended(browser.pid)


class TestExited:
    """A profile is given to the next browser only after ``exited``."""

    @pytest.mark.parametrize("layout", ["_client", "_connection"])
    @pytest.mark.parametrize("returncode", [None, 1, 0])
    async def test_without_held_processes_a_clean_end_of_the_driver_counts(
        self, layout, returncode
    ):
        driver = driver_process(returncode=returncode)
        handle = await launched(driver=driver, layout=layout)
        assert handle.exited() is (returncode == 0)

    @pytest.mark.parametrize("persistent", [True, False])
    async def test_without_held_processes_a_close_that_returned_counts(
        self, persistent
    ):
        handle = await launched(persistent=persistent)
        await handle.kill()
        assert not handle.exited(), "a kill of unknown processes confirms nothing"
        first, last = handle.close_browser, handle.close_context
        if not persistent:
            first, last = last, first
        await first()
        assert not handle.exited()

        async def broken():
            raise RuntimeError("close failed")

        owner = handle._context if persistent else handle._browser
        owner.close = broken
        with pytest.raises(RuntimeError):
            await last()
        assert not handle.exited()
        owner.close = nothing
        await last()
        assert handle.exited()

    async def test_a_held_process_that_runs_overrules_every_other_sign(self, spawn):
        browser = spawn()
        handle = await launched(browser.pid, driver=driver_process(returncode=0))
        await handle.close_browser()
        assert not handle.exited()
        browser.kill()
        browser.wait(30)
        assert handle.exited() and handle.exited()


class FakePlaywright:
    """A Playwright whose driver records in ``events`` when it starts and stops.

    ``stop`` ends the driver with status 0, unless ``stop_hangs``.
    """

    def __init__(self, monkeypatch) -> None:
        self.events: list = []
        self.may_start = asyncio.Event()
        self.may_start.set()
        self.start_error: Exception | None = None
        self.stop_hangs = False
        self.sink = SimpleNamespace(launch_started=self.events.append)
        self.plan = SimpleNamespace(persistent=False, timeout_s=5.0)
        api = SimpleNamespace(Error=Error, async_playwright=lambda: self)
        monkeypatch.setattr(driver_module, "load_playwright", lambda: api)
        monkeypatch.setattr(driver_module, "check_event_loop", lambda: None)
        monkeypatch.setattr(driver_module, "CLEANUP_TIMEOUT_S", 20.0)

    async def start(self):
        self.events.append("starting")
        await self.may_start.wait()
        if self.start_error:
            raise self.start_error
        self.process = driver_process()
        self._client = SimpleNamespace(_transport=SimpleNamespace(_proc=self.process))
        return SimpleNamespace(stop=self.stop)

    async def stop(self) -> None:
        self.events.append("stop")
        if self.stop_hangs:
            await asyncio.Event().wait()
        self.process.returncode = 0

    def launch(self) -> asyncio.Task:
        return asyncio.create_task(PlaywrightDriver().launch(self.plan, self.sink))

    def handle(self) -> PlaywrightBrowser:
        return next(e for e in self.events if isinstance(e, PlaywrightBrowser))


class TestFailedLaunch:
    @pytest.fixture
    def playwright(self, monkeypatch):
        return FakePlaywright(monkeypatch)

    async def test_a_driver_that_did_not_start_holds_no_profile(self, playwright):
        playwright.start_error = Error("no driver")
        with pytest.raises(Error, match="no driver"):
            await playwright.launch()
        assert playwright.events == ["starting"]

    async def test_a_driver_without_a_browser_is_stopped_and_has_exited(
        self, playwright, monkeypatch
    ):
        async def no_candidate(self, api, playwright, plan):
            raise BrowserUnavailableError("no usable Chromium was found")

        monkeypatch.setattr(PlaywrightDriver, "_open", no_candidate)
        with pytest.raises(BrowserUnavailableError):
            await playwright.launch()
        assert playwright.events[-1] == "stop" and playwright.handle().exited()

    async def test_a_start_cut_short_is_let_finish_and_then_stopped(self, playwright):
        playwright.may_start.clear()
        launch = playwright.launch()
        await wait_until(lambda: playwright.events)
        launch.cancel()
        await asyncio.sleep(0.01)
        playwright.may_start.set()
        await asyncio.wait({launch})
        assert launch.cancelled()
        await wait_until(lambda: playwright.events == ["starting", "stop"])

    @pytest.mark.parametrize("stop_hangs", [False, True])
    async def test_a_second_cancel_lets_the_cleanup_finish(
        self, playwright, monkeypatch, stop_hangs
    ):
        playwright.stop_hangs = stop_hangs
        monkeypatch.setattr(driver_module, "CLEANUP_TIMEOUT_S", 0.1)
        killed = []
        monkeypatch.setattr(
            driver_module, "_end_processes", lambda *_: killed.append(True)
        )

        async def hang(*_):
            await asyncio.Event().wait()

        async def close():
            playwright.events.append("close_context")
            await hang()

        async def opened(self, api, playwright, plan):
            return None, SimpleNamespace(
                pages=[],
                on=lambda *_: None,
                add_init_script=no_script,
                new_page=hang,
                close=close,
            )

        monkeypatch.setattr(PlaywrightDriver, "_open", opened)
        launch = playwright.launch()
        await wait_until(lambda: len(playwright.events) == 2)
        launch.cancel()
        await wait_until(lambda: "close_context" in playwright.events)
        launch.cancel()
        await asyncio.wait({launch})
        assert launch.cancelled() and "stop" in playwright.events
        assert bool(killed) is stop_hangs
        assert playwright.handle().exited() is not stop_hangs
