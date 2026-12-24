"""Recognize a KT that a package manager installed, and name its commands.

Such an install is updated and removed by that package manager alone: the launcher runs
the release the package brought and never the ones in the home folder. The package says
who installed it in ``installed-by.json`` beside its ``python/`` folder. A Homebrew cask
cannot add a file to a signed app, there Homebrew's own Caskroom tells it.
"""

import json
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.launcher.paths import site_packages_dir

MARK = "installed-by.json"
HOW_TO_ADD_SOURCE = "https://terrarium.kohaku-lab.org/en/docs/guides/package-managers"

CASK = "kohakuterrarium"
CASKROOMS = (Path("/opt/homebrew/Caskroom"), Path("/usr/local/Caskroom"))

# where the lists of package sources lie, for the managers that need ours
SOURCE_FILES = {
    "apt": (Path("/etc/apt/sources.list.d"), "kohakuterrarium*.sources"),
    "dnf": (Path("/etc/yum.repos.d"), "kohakuterrarium*.repo"),
    "zypper": (Path("/etc/zypp/repos.d"), "kohakuterrarium*.repo"),
}

UPDATE = {
    "apt": "sudo apt update && sudo apt install --only-upgrade {package}",
    "dnf": "sudo dnf upgrade --refresh {package}",
    "zypper": "sudo zypper refresh && sudo zypper update {package}",
    "brew": "brew update && brew upgrade {package}",
    "winget": "winget upgrade --id {package}",
}
REPAIR = {
    "apt": "sudo apt install --reinstall {package}",
    "dnf": "sudo dnf reinstall {package}",
    "zypper": "sudo zypper install --force {package}",
    "brew": "brew reinstall {package}",
    "winget": "winget install --force --id {package}",
}
REMOVE = {
    "apt": "sudo apt remove {package}",
    "dnf": "sudo dnf remove {package}",
    "zypper": "sudo zypper remove {package}",
    "brew": "brew uninstall {package}",
    "winget": "winget uninstall --id {package}",
}


@dataclass(frozen=True)
class PackageInstall:
    """One installed package: who installed it, its name and the folder it owns."""

    manager: str
    package: str
    root: Path

    @property
    def release(self) -> Path:
        """The release a package brings unpacked; absent when it brings an archive."""
        return self.root / "release"

    @property
    def packed(self) -> Path:
        """The folder of the archive a package brings instead."""
        return self.root / "bundled-release"

    @property
    def in_place(self) -> bool:
        """Whether KT runs from the package's own files."""
        return site_packages_dir(self.release).is_dir()

    @property
    def has_source(self) -> bool:
        """Whether the package manager knows where newer versions come from."""
        if self.manager not in SOURCE_FILES:
            return True
        folder, names = SOURCE_FILES[self.manager]
        return any(folder.glob(names))

    def update_command(self) -> str:
        return UPDATE[self.manager].format(package=self.package)

    def repair_command(self) -> str:
        return REPAIR[self.manager].format(package=self.package)

    def remove_command(self) -> str:
        return REMOVE[self.manager].format(package=self.package)


def package_install(python: str | Path | None = None) -> PackageInstall | None:
    """The package that ``python`` (default: this interpreter) belongs to, if any."""
    # a venv links to its base interpreter: only the folder is resolved, not the link
    folder = Path(python or sys.executable).parent.resolve()
    for root in (folder.parent.parent, folder.parent, folder):
        if (found := _marked(root)) or (found := _cask(root)):
            return found
    return None


def _marked(root: Path) -> PackageInstall | None:
    try:
        said = json.loads((root / MARK).read_text(encoding="utf-8-sig"))
        manager, package = said["manager"], said["package"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if manager == "dnf" and not shutil.which("dnf") and shutil.which("zypper"):
        manager = "zypper"
    if manager not in UPDATE or not isinstance(package, str):
        return None
    return PackageInstall(manager, package, root)


def _cask(root: Path) -> PackageInstall | None:
    if root.name != "Resources" or not root.parents[1].name.endswith(".app"):
        return None
    if any((room / CASK).is_dir() for room in CASKROOMS):
        return PackageInstall("brew", CASK, root)
    return None


__all__ = ["HOW_TO_ADD_SOURCE", "MARK", "PackageInstall", "package_install"]
