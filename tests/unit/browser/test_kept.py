"""The kept browser when the computer changed under it: another program, a leftover."""

import asyncio
import os
import subprocess
import sys
from pathlib import Path

import pytest

from kohakuterrarium.browser.driver.launch import LaunchPlan
from kohakuterrarium.browser.kept import window as window_module
from kohakuterrarium.browser.kept.browser import KeptBrowser
from kohakuterrarium.browser.kept.folder import is_open
from kohakuterrarium.browser.kept.window import Window
from kohakuterrarium.utils.file.lock import FileLock
from tests.helpers.browser.driver import ScriptedDriver

pytestmark = pytest.mark.timeout(60)

PLAN = LaunchPlan((), True, (), "", (800, 600))
# Holds a profile the way a browser does on each system.
HOLDS = """import os, sys
if sys.platform == "win32":
    kept = open(sys.argv[1] + "/lockfile", "w")
else:
    os.symlink(f"here-{os.getpid()}", sys.argv[1] + "/SingletonLock")
print("held", flush=True)
sys.stdin.read()
"""


class Programs:
    """The browsers of a computer, which come and go."""

    def __init__(self, *there: str) -> None:
        self.there = list(there)

    def usable(self) -> list[str]:
        return self.there

    def path_of(self, name: str) -> Path | None:
        return Path(name) if name in self.there else None


class Tabs:
    """A session that only takes part."""

    def __getattr__(self, name: str):
        return lambda *args: None


async def start(kept: KeptBrowser) -> tuple[str, str]:
    """The program that a session gets, and what it is told."""
    lease, run = await kept.lease(PLAN, Tabs())
    (kept.folder.profile(run.program) / "Local State").parent.mkdir(exist_ok=True)
    (kept.folder.profile(run.program) / "Local State").touch()
    await lease.close_context()
    return run.program, run.notice


async def test_logins_do_not_change_their_browser_in_silence(tmp_path):
    """Chrome is taken → it is uninstalled: Edge, and the session is told once →
    Chrome is back: still Edge → the user picks Chrome, whose logins never went."""
    programs = Programs("chrome", "msedge")
    kept = KeptBrowser(tmp_path / "kept", ScriptedDriver(), programs)
    assert await start(kept) == ("chrome", "")

    programs.there = ["msedge"]
    program, told = await start(kept)
    assert program == "msedge"
    assert "Google Chrome" in told and "Microsoft Edge" in told
    assert await start(kept) == ("msedge", "")

    programs.there = ["chrome", "msedge"]
    assert await start(kept) == ("msedge", "")
    assert kept.folder.with_logins() == ["chrome", "msedge"]
    await kept.use("chrome")
    assert (await start(kept))[0] == "chrome"


async def test_a_login_until_the_browser_closes_ends_with_kohakuterrarium(tmp_path):
    """The browser of an ended KT was killed, so the next one has such a login back: it is
    over → one of this KT outlives a restart of the browser, also after a crash."""

    def login(name: str, expires: float) -> dict:
        place = {"domain": "site.test", "path": "/"}
        return {"name": name, "value": "yes", "expires": expires, **place}

    def comes_back(browser) -> None:
        browser.jar = {one["name"]: one for one in left}

    left = [login("lasts", 4e9), login("passes", -1)]
    driver = ScriptedDriver(comes_back)
    kept = KeptBrowser(tmp_path / "kept", driver, Programs("chrome"))
    lease, _ = await kept.lease(PLAN, Tabs())
    assert list(driver.browser.jar) == ["lasts"]

    await driver.browser.set_cookies([login("now", -1)])
    await lease.close_context()
    left = [login("lasts", 4e9)]
    lease, _ = await kept.lease(PLAN, Tabs())
    assert list(driver.browser.jar) == ["lasts", "now"]

    driver.browser.connected = False
    left = [login("lasts", 4e9), login("later", -1)]
    await lease.close_context()
    await kept.lease(PLAN, Tabs())
    assert set(driver.browser.jar) == {"lasts", "now", "later"}


async def test_a_leftover_of_an_ended_run_does_not_keep_the_logins(tmp_path):
    """A browser that an ended KohakuTerrarium left has the profile open."""
    kept = KeptBrowser(tmp_path / "kept", ScriptedDriver(), Programs("chrome"))
    await start(kept)
    profile = kept.folder.profile("chrome")
    left = await asyncio.to_thread(
        subprocess.Popen,
        [sys.executable, "-c", HOLDS, str(profile)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    try:
        assert (await asyncio.to_thread(left.stdout.readline)).strip() == b"held"
        kept.folder.note_holder(left.pid, "chrome")
        assert is_open(profile)
        # an ended child stays in the list of a POSIX system until it is waited for
        ended = asyncio.create_task(asyncio.to_thread(left.wait))
        assert await start(kept) == ("chrome", "")
        await ended
    finally:
        left.kill()
        await asyncio.to_thread(left.wait)
        left.stdin.close()
        left.stdout.close()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows frees the lock itself")
async def test_a_lock_of_another_time_names_a_process_that_is_another_one(tmp_path):
    """A container was killed and made anew: its first processes have the old numbers."""
    kept = KeptBrowser(tmp_path / "kept", ScriptedDriver(), Programs("chrome"))
    await start(kept)
    lock = kept.folder.profile("chrome") / "SingletonLock"
    lock.symlink_to(f"container-before-{os.getpid()}")
    assert is_open(kept.folder.profile("chrome"))
    os.utime(lock, (1_000_000_000, 1_000_000_000), follow_symlinks=False)
    assert await start(kept) == ("chrome", "")
    # with it there, Chromium takes the profile for one that is open elsewhere
    assert not lock.is_symlink()


@pytest.mark.parametrize(
    ("pages", "ends"),
    [
        pytest.param([0, 4, 1, 1, 1], True, id="closed"),
        pytest.param([0, 0, 1, 1, 1, 1, 1], False, id="still-starting"),
        pytest.param([3, 1, 1, 3, 1, 1, 3], False, id="between-two-pages"),
    ],
)
async def test_the_closed_window_of_a_browser_that_runs_on_ends_it(
    monkeypatch, pages, ends
):
    """On a Mac the red button closes the window and not the browser."""
    program = await asyncio.to_thread(
        subprocess.Popen,
        [sys.executable, "-c", "import sys; sys.stdin.read()"],
        stdin=subprocess.PIPE,
    )
    looks, seen = iter(pages), asyncio.Event()

    def counted(_browser: int) -> int:
        if (found := next(looks, None)) is None:
            loop.call_soon_threadsafe(seen.set)
            return pages[-1] if ends else 3
        return found

    loop = asyncio.get_running_loop()
    monkeypatch.setattr(window_module, "OUTLIVES_WINDOWS", True)
    monkeypatch.setattr(window_module, "LOOK_S", 0.01)
    monkeypatch.setattr(window_module, "_page_processes", counted)
    window = Window(program)
    waiting = asyncio.create_task(window.closed())
    try:
        if ends:
            await asyncio.wait_for(waiting, 30)
        else:
            await asyncio.wait_for(seen.wait(), 30)
        assert window.open() is not ends
    finally:
        waiting.cancel()
        program.kill()
        await asyncio.to_thread(program.wait)


async def test_a_browser_that_follows_the_window_at_once_keeps_the_logins(
    tmp_path, monkeypatch
):
    """The user closes the window; a creature opens the browser before that is noticed."""
    program = await asyncio.to_thread(
        subprocess.Popen,
        [sys.executable, "-c", "import sys; sys.stdin.read()"],
        stdin=subprocess.PIPE,
    )
    noticed = asyncio.Event()

    class LateWindow(Window):
        async def closed(self) -> None:
            await noticed.wait()

    async def opened(*args) -> Window:
        return LateWindow(program)

    monkeypatch.setattr("kohakuterrarium.browser.kept.browser.open_window", opened)
    kept = KeptBrowser(tmp_path / "kept", ScriptedDriver(), Programs("chrome"))
    lock = FileLock(kept.folder.lock)
    try:
        await kept.sign_in()
        program.stdin.close()
        await asyncio.to_thread(program.wait)
        lease, _ = await kept.lease(PLAN, Tabs())
        noticed.set()
        for _ in range(20):
            await asyncio.sleep(0)
        assert lock.is_taken()
        await lease.close_context()
        assert not lock.is_taken()
    finally:
        program.kill()
        await asyncio.to_thread(program.wait)
