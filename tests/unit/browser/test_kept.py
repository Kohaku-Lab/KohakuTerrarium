"""The kept browser when the computer changed under it: another program, a leftover."""

import asyncio
import subprocess
import sys
from pathlib import Path

import pytest

from kohakuterrarium.browser.kept.browser import KeptBrowser
from kohakuterrarium.browser.kept.folder import is_open
from kohakuterrarium.browser.launch import LaunchPlan
from tests.helpers.browser_driver import ScriptedDriver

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
