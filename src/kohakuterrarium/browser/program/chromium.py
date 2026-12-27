"""Chromium: the build Playwright was made for, in a folder of KohakuTerrarium."""

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from kohakuterrarium.browser.program.playwright import PlaywrightFiles
from kohakuterrarium.browser.program.wheels import CHROMIUM
from kohakuterrarium.utils.fetching.errors import FetchError
from kohakuterrarium.utils.fetching.files import continue_file, elsewhere, unpack
from kohakuterrarium.utils.fetching.once import Report
from kohakuterrarium.utils.file.atomic import move_to

# Megabytes to download, by system.
SIZES = {"win": 332, "mac": 204, "linux": 218}
_NAMES = {
    "win32": ("chrome-win*/chrome.exe",),
    "darwin": ("chrome-mac*/*.app/Contents/MacOS/*",),
}
_LINUX_NAMES = ("chrome-linux*/chrome",)
_BUILD = re.compile(r"chromium v(\d+)")
_ADDRESS = re.compile(r"Download (?:url|fallback \d+):\s+(https?://\S+chrom\S+\.zip)")
_LACKS = "error while loading shared libraries"
_MB = 1_000_000


class ChromiumFiles:
    """The unpacked builds in ``folder``, each in a folder of its number."""

    def __init__(self, folder: Path, playwright: PlaywrightFiles) -> None:
        self._folder = folder
        self._playwright = playwright

    def program(self) -> Path | None:
        """The program of the newest build that is there."""
        builds = [p for p in self._folder.glob("chromium-*") if p.name[9:].isdigit()]
        for build in sorted(builds, key=lambda p: int(p.name[9:]), reverse=True):
            if found := _program_in(build):
                return found
        return None

    async def get(self, report: Report) -> None:
        """Fetch the build this Playwright wants, and go on with a broken-off one."""
        said = await asyncio.to_thread(
            self._playwright.ask, "install", "--dry-run", "--no-shell", "chromium"
        )
        build, addresses = _BUILD.search(said), _ADDRESS.findall(said)
        if build is None or not addresses:
            raise FetchError("Playwright has no Chromium for this system")
        target = self._folder / f"chromium-{build[1]}"
        if target.is_dir():
            return
        archive = self._folder / f"{target.name}.zip"
        size = SIZES.get(_kind(), 0)

        await _from_one_of(addresses, archive, size, report)
        report("unpacking Chromium")
        await asyncio.to_thread(self._put, archive, target)
        await asyncio.to_thread(self._drop_older, target)

    def _put(self, archive: Path, target: Path) -> None:
        fresh = self._folder / f"new-{target.name}"
        shutil.rmtree(fresh, ignore_errors=True)
        try:
            unpack(archive, fresh)
        finally:
            archive.unlink(missing_ok=True)
        move_to(fresh, target)

    def _drop_older(self, keep: Path) -> None:
        for build in self._folder.glob("chromium-*"):
            if build != keep:
                shutil.rmtree(build, ignore_errors=True)

    def lacks(self) -> str:
        """The command that brings the system libraries Chromium misses here; blocks."""
        program = self.program()
        if program is None or not sys.platform.startswith("linux"):
            return ""
        tried = subprocess.run(
            [str(program), "--version"], capture_output=True, text=True, timeout=30
        )
        if _LACKS not in tried.stderr:
            return ""
        said = self._playwright.ask("install-deps", "--dry-run", "chromium")
        return said.strip() or tried.stderr.strip()

    def delete(self) -> None:
        """Remove every build and what was begun; blocks."""
        for path in self._folder.glob("*chromium-*"):
            if path.is_file():
                path.unlink(missing_ok=True)
                continue
            try:
                # a build that runs keeps its name, and then all of it
                gone = path.rename(path.with_name(f"new-{path.name}"))
            except OSError as exc:
                raise FetchError("a browser still runs; try again later") from exc
            shutil.rmtree(gone, ignore_errors=True)


async def _from_one_of(
    addresses: list[str], archive: Path, size: int, report: Report
) -> None:
    for address in addresses:

        def progress(done: int, address: str = address) -> None:
            source = f" ({host})" if (host := elsewhere(address)) else ""
            report(f"downloading Chromium, {done // _MB} of {size} MB{source}")

        checksum = CHROMIUM.get(address.partition("/builds/cft/")[2], "")
        try:
            return await continue_file(address, archive, checksum, progress)
        except FetchError:
            if address == addresses[-1]:
                raise


def playwrights_own(playwright: PlaywrightFiles) -> Path | None:
    """The program ``playwright install`` has put there that this Playwright takes."""
    driver = playwright.driver()
    if driver is None:
        return None
    try:
        listed = json.loads((driver / "package" / "browsers.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None
    build = next(b["revision"] for b in listed["browsers"] if b["name"] == "chromium")
    folder = _own_folder(driver / "package") / f"chromium-{build}"
    whole = (folder / "INSTALLATION_COMPLETE").is_file()
    return _program_in(folder) if whole else None


def _program_in(build: Path) -> Path | None:
    for name in _NAMES.get(sys.platform, _LINUX_NAMES):
        if found := next(build.glob(name), None):
            return found
    return None


def _own_folder(package: Path) -> Path:
    chosen = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "")
    if chosen == "0":
        return package / ".local-browsers"
    if chosen:
        return Path(chosen)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright"
    if sys.platform == "darwin":
        return Path.home() / "Library/Caches/ms-playwright"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / (
        "ms-playwright"
    )


def _kind() -> str:
    return {"win32": "win", "darwin": "mac"}.get(sys.platform, "linux")
