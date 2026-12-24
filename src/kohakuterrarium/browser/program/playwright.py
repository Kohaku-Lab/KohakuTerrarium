"""Playwright, as it is installed or in the files KohakuTerrarium fetched itself."""

import asyncio
import importlib
import importlib.util
import os
import platform
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

from kohakuterrarium.browser.program.wheels import GREENLET, PLAYWRIGHT, VERSION
from kohakuterrarium.utils.fetching.once import Report
from kohakuterrarium.utils.fetching.wheels import Wheel, fetched

_SYSTEMS = {"win32": "win", "darwin": "mac", "linux": "linux"}
_MACHINES = {"amd64": "amd64", "x86_64": "amd64", "arm64": "arm64", "aarch64": "arm64"}
# A Python without its global lock takes wheels of its own.
_FREE = "t" if sysconfig.get_config_var("Py_GIL_DISABLED") else ""
PYTHON = f"cp{sys.version_info[0]}{sys.version_info[1]}{_FREE}"
SAID = "downloading what drives the browser"
# How long Playwright may take to say what it would download.
ASK_S = 60.0


def system() -> str:
    """This system as the tables of files name it, empty when Playwright has none."""
    if hasattr(sys, "getandroidapilevel"):
        return ""
    if sys.platform == "linux" and platform.libc_ver()[0] != "glibc":
        return ""
    kind = _SYSTEMS.get(sys.platform)
    machine = _MACHINES.get(platform.machine().lower())
    return f"{kind}-{machine}" if kind and machine else ""


def wheels_here() -> tuple[Wheel, Wheel] | None:
    """Playwright and greenlet for this Python on this system."""
    found = PLAYWRIGHT.get(system()), GREENLET.get(f"{PYTHON}-{system()}")
    return found if all(found) else None


class PlaywrightFiles:
    """Playwright inside ``folder``, one unpacked version beside another."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    @property
    def path(self) -> Path:
        """What a Python has to search for the version this KohakuTerrarium knows."""
        return self._folder / f"playwright-{VERSION}-{PYTHON}"

    def unpacked(self) -> Path | None:
        """The folder of the version that is there; an older one until it is replaced."""
        others = sorted(self._folder.glob(f"playwright-*-{PYTHON}"), reverse=True)
        return next((p for p in (self.path, *others) if _whole(p)), None)

    @property
    def newer(self) -> bool:
        """Whether only an older version than the known one is there."""
        return self.unpacked() not in (None, self.path)

    @property
    def of_other_python(self) -> bool:
        """Whether what was fetched only fits the Python of an earlier KohakuTerrarium."""
        others = self._folder.glob("playwright-*-cp*")
        return not self.usable() and any(_whole(path) for path in others)

    def driver(self) -> Path | None:
        """The folder of Playwright's own program, of whichever Playwright is used."""
        if _installed():
            origin = importlib.util.find_spec("playwright").origin
            return Path(origin).parent / "driver"
        found = self.unpacked()
        return None if found is None else found / "playwright" / "driver"

    def usable(self) -> bool:
        return self.driver() is not None

    def make_importable(self) -> None:
        """Let this process import it; an installed Playwright goes first."""
        if _installed():
            return
        found = self.unpacked()
        if found is not None and str(found) not in sys.path:
            sys.path.append(str(found))
            importlib.invalidate_caches()

    async def get(self, report: Report) -> None:
        """Fetch the known version, unless a usable one is there already."""
        wheels = wheels_here()
        if self.path.is_dir() or wheels is None or (_installed() and not self.newer):
            return
        whole = sum(wheel.size for wheel in wheels)
        fresh = await fetched(wheels[0], self._folder, report, SAID, whole=whole)
        more = await fetched(
            wheels[1], self._folder, report, SAID, wheels[0].size, whole
        )
        await asyncio.to_thread(self._join, fresh, more)

    def _join(self, fresh: Path, more: Path) -> None:
        for part in list(more.iterdir()):
            part.rename(fresh / part.name)
        more.rmdir()
        fresh.rename(self.path)
        for other in self._folder.glob("playwright-*"):
            # one that this process has loaded stays until the next version
            if other != self.path and str(other) not in sys.path:
                _delete(other)

    def ask(self, *arguments: str) -> str:
        """What Playwright's own program answers; blocks."""
        driver = self.driver()
        node = os.environ.get("PLAYWRIGHT_NODEJS_PATH") or driver / (
            "node.exe" if sys.platform == "win32" else "node"
        )
        answer = subprocess.run(
            [str(node), str(driver / "package" / "cli.js"), *arguments],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=ASK_S,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return answer.stdout


def _delete(folder: Path) -> None:
    """Delete ``folder`` whole, or leave it whole while a program has it open."""
    going = folder.with_name(f"old-{folder.name}")
    try:
        folder.rename(going)
    except OSError:
        return
    shutil.rmtree(going, ignore_errors=True)


def _whole(path: Path) -> bool:
    here = path / "playwright" / "async_api", path / "greenlet"
    return all(part.is_dir() for part in here)


def _installed() -> bool:
    """Whether Playwright can be imported from elsewhere than a fetched folder."""
    found = importlib.util.find_spec("playwright")
    if found is None or not found.origin:
        return False
    return not Path(found.origin).parents[1].name.startswith("playwright-")
