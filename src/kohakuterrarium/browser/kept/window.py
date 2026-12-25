"""A plain window of a browser on a profile, for the user's own hands."""

import asyncio
import os
import signal
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

from kohakuterrarium.browser.driver.processes import kill_tree
from kohakuterrarium.browser.errors import BrowserLaunchError
from kohakuterrarium.browser.kept.folder import Holder
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

CLOSE_S = 5.0
# A program that cannot show a window has ended by then.
START_S = 1.0
SET_UP_S = 30.0
LOOK_S = 0.5
# On a Mac a browser runs on after its last window was closed.
OUTLIVES_WINDOWS = sys.platform == "darwin"
PS_TIMEOUT_S = 5.0
# One spare process for pages may be left when no page is; it is seen so many times.
_SPARE, _EMPTY_LOOKS = 1, 3
START_PAGE = "about:blank"
# The logins are stored in the way the browser reads them when it is driven.
_ARGS = (
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-background-mode",
    "--password-store=basic",
    "--use-mock-keychain",
)


class Window:
    """One started program with its window; nothing drives it."""

    def __init__(self, program: subprocess.Popen | Holder) -> None:
        # A ``Holder`` is a window that an earlier run of KohakuTerrarium opened.
        self._program = program

    @property
    def pid(self) -> int:
        return self._program.pid

    def open(self) -> bool:
        if isinstance(self._program, Holder):
            return self._program.running()
        return self._program.poll() is None

    async def closed(self) -> None:
        """Wait until the user closed it; a program that runs on without one is ended."""
        had_page, empty = False, 0
        while self.open():
            await asyncio.sleep(LOOK_S)
            if not OUTLIVES_WINDOWS:
                continue
            pages = await asyncio.to_thread(_page_processes, self.pid)
            had_page = had_page or pages > _SPARE
            empty = empty + 1 if had_page and pages <= _SPARE else 0
            if empty == _EMPTY_LOOKS:
                with suppress(ProcessLookupError):
                    os.kill(self.pid, signal.SIGTERM)

    async def close(self) -> None:
        """Ask it to close as its own button does, and end it when it does not."""
        if not self.open():
            return
        if sys.platform == "win32":
            await asyncio.to_thread(_ask_windows, self.pid)
        else:
            os.kill(self.pid, signal.SIGTERM)
        try:
            await asyncio.wait_for(self.closed(), CLOSE_S)
        except asyncio.TimeoutError:
            await asyncio.to_thread(kill_tree, self.pid)


def _page_processes(browser: int) -> int:
    """How many processes for pages ``browser`` has, those of its extensions left out."""
    try:
        told = subprocess.run(
            ["ps", "-ww", "-axo", "ppid=,command="],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=PS_TIMEOUT_S,
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        logger.debug("ps failed", error=type(exc).__name__)
        return _SPARE + 1
    return sum(
        line.split(None, 1)[0] == str(browser)
        and "--type=renderer" in line
        and "--extension-process" not in line
        for line in told.splitlines()
        if line.strip()
    )


def has_screen() -> bool:
    """Whether a window can be shown on this computer."""
    if not sys.platform.startswith("linux"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


async def open_window(
    program: Path, profile: Path, own: bool, page: str = ""
) -> Window:
    """Start ``program`` on ``profile``; ``own`` is one that KohakuTerrarium fetched."""
    if not has_screen():
        raise BrowserLaunchError("this computer has no screen to show a window on")
    profile.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(_let_sandbox_read, program)
    arguments = [str(program), f"--user-data-dir={profile}", *_ARGS]
    if own and sys.platform.startswith("linux"):
        # its sandbox needs rights that only an installed package gets
        arguments.append("--no-sandbox")
    try:
        process = subprocess.Popen(
            [*arguments, page or START_PAGE],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as exc:
        raise BrowserLaunchError(f"the browser did not start: {exc}") from exc
    window = Window(process)
    await asyncio.sleep(START_S)
    if not window.open():
        raise BrowserLaunchError("the browser ended before it showed a window")
    return window


def _let_sandbox_read(program: Path) -> None:
    """Let the sandbox of an unpacked Chromium read its folder; its own set-up does it.

    Without that its window opens on Windows and never loads a page.
    """
    set_up = program.with_name("setup.exe")
    if sys.platform != "win32" or not set_up.is_file():
        return
    try:
        subprocess.run(
            [str(set_up), f"--configure-browser-in-directory={program.parent}"],
            capture_output=True,
            timeout=SET_UP_S,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.warning("The browser's folder was not prepared", error=str(exc))


def _ask_windows(pid: int) -> None:
    subprocess.run(
        ["taskkill", "/PID", str(pid)],
        capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
