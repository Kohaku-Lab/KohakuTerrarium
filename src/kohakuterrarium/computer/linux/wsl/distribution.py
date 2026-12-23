"""The WSL distribution that holds the desks: whether it is there, making and deleting it."""

from pathlib import Path

from kohakuterrarium.computer.linux.bundle import (
    packages_version,
    packed,
    version_of,
    wsl_files,
)
from kohakuterrarium.computer.linux.names import home_name
from kohakuterrarium.computer.linux.wsl.command import WslError, run_inside, wsl
from kohakuterrarium.computer.places.protocol import Report
from kohakuterrarium.computer.places.setup import SetUp
from kohakuterrarium.utils.config_dir import config_path

NAME = "KohakuTerrarium"
# What Microsoft's list calls the system the desktop is made of.
SYSTEM = "Debian"
# No Windows drives, no Windows programs.
CLOSED = b"""[automount]
enabled=false
mountFsTab=false
[interop]
enabled=false
appendWindowsPath=false
"""
SCRIPTS_VERSION = "/opt/kt-system/version"


class Distribution:
    """One distribution for all desks of this KohakuTerrarium, apart from the user's own."""

    def __init__(self, name: str = "", folder: Path | None = None) -> None:
        self.name = name or f"{NAME}-{home_name()[:6]}"
        self.folder = folder or config_path() / "computer" / "wsl"
        self.set_up = SetUp()
        self._current = False

    @property
    def _done(self) -> Path:
        """Holds the version of the programs once they are all installed."""
        return self.folder / "programs"

    async def exists(self) -> bool:
        try:
            listed = await wsl("--list", "--quiet")
        except WslError:
            # what it answers while there is no distribution at all
            return False
        return self.name in listed.split()

    async def ready(self) -> bool:
        """Whether it is there with the programs this version needs."""
        try:
            done = self._done.read_text("utf-8")
        except OSError:
            return False
        return done == packages_version() and await self.exists()

    async def make(self, report: Report) -> None:
        """Install the system and its programs, or wait for that; it survives the caller."""
        await self.set_up.run(self._make, report)

    async def _make(self, report: Report) -> None:
        if not await self.exists():
            report("getting Debian")
            self.folder.mkdir(parents=True, exist_ok=True)
            await wsl(
                *("--install", SYSTEM, "--name", self.name),
                *("--location", str(self.folder / "disk"), "--no-launch"),
                timeout=None,
            )
        await run_inside(
            self.name, "sh", "-c", "cat > /etc/wsl.conf", input=CLOSED, timeout=None
        )
        await wsl("--terminate", self.name)
        await self.update()
        report("installing programs")
        await run_inside(self.name, "sh", "/opt/kt-system/packages.sh", timeout=None)
        self._done.write_text(packages_version(), encoding="utf-8")

    async def update(self) -> None:
        """Bring the scripts in it to this version, once per run."""
        if self._current:
            return
        files = wsl_files()
        version = version_of(files)
        there = await run_inside(
            self.name, "sh", "-c", f"cat {SCRIPTS_VERSION} 2>/dev/null || :"
        )
        if there.strip() != version:
            files["kt-system/version"] = version.encode()
            await run_inside(
                *(self.name, "tar", "--extract", "--no-same-owner", "--directory"),
                "/opt",
                input=packed(files),
            )
        self._current = True

    async def delete(self) -> None:
        """Delete it with everything in it."""
        self._current = False
        self._done.unlink(missing_ok=True)
        if await self.exists():
            await wsl("--unregister", self.name, timeout=None)
