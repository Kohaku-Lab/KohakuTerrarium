"""Recognize a KT that a package manager installed, and name its commands.

Such an install is updated and removed by that package manager alone: the launcher runs
the release the package brought and never the ones in the home folder. The package says
who installed it in ``installed-by.json`` beside its ``python/`` folder. The desktop app
from winget or a Homebrew cask says nothing: it is the app of the download and updates itself.
A manager that is not in the tables below is as good as those that are; its package may bring
a name to show and its commands (``docs/en/guides/package-managers.md``).

A package that brings its release packed is only the start of KT: what runs is a copy of
its Python beside the unpacked release (``runtimes.py``), so that an update takes nothing
away from a KT that is open. The ``installed-by.json`` of a copy names the package's folder.
"""

import json
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.launcher.paths import (
    RELEASE_ARCHIVE_SUFFIXES,
    bundled_release_dir,
    manifest_path,
    site_packages_dir,
)
from kohakuterrarium.launcher.tree_ops import read_manifest
from kohakuterrarium.launcher.versions import version_key

MARK = "installed-by.json"
HOME = "home"
# the manager of a package that does not say which one it is
EXTERNAL = "external"
# what a package may say beside its manager and its name, each a text that is only shown
SHOWN = ("name", "update", "repair", "remove")
SITE = "https://terrarium.kohaku-lab.org"

# where the lists of package sources lie, for the managers that need ours
SOURCE_FILES = {
    "apt": (Path("/etc/apt/sources.list.d"), "kohakuterrarium*.sources"),
    "dnf": (Path("/etc/yum.repos.d"), "kohakuterrarium*.repo"),
    "zypper": (Path("/etc/zypp/repos.d"), "kohakuterrarium*.repo"),
}

ADD_SOURCE = {
    "apt": "sudo curl -fsSLo /etc/apt/sources.list.d/{name}.sources "
    "{site}/apt/{name}.sources && sudo apt update",
    "dnf": "sudo curl -fsSLo /etc/yum.repos.d/{name}.repo {site}/rpm/{name}.repo",
    "zypper": "sudo curl -fsSLo /etc/zypp/repos.d/{name}.repo {site}/rpm/{name}.repo",
}

UPDATE = {
    "apt": "sudo apt update && sudo apt install --only-upgrade {package}",
    "dnf": "sudo dnf upgrade --refresh {package}",
    "zypper": "sudo zypper refresh && sudo zypper update {package}",
    "brew": "brew update && brew upgrade {package}",
}
REPAIR = {
    "apt": "sudo apt install --reinstall {package}",
    "dnf": "sudo dnf reinstall {package}",
    "zypper": "sudo zypper install --force {package}",
    "brew": "brew reinstall {package}",
}
REMOVE = {
    "apt": "sudo apt remove {package}",
    "dnf": "sudo dnf remove {package}",
    "zypper": "sudo zypper remove {package}",
    "brew": "brew uninstall {package}",
}


@dataclass(frozen=True)
class PackageInstall:
    """One installed package: who installed it, its name and the folder it owns."""

    manager: str
    package: str
    root: Path
    # The folder this KT runs from, when that is a copy and not the package itself.
    copy: Path | None = None
    # What the package says of its manager: the name to show, and the commands in place of ours.
    name: str = ""
    update: str = ""
    repair: str = ""
    remove: str = ""

    @property
    def called(self) -> str:
        """The name of the package manager for people; empty when nobody told it."""
        return self.name or ("" if self.manager == EXTERNAL else self.manager)

    @property
    def python(self) -> Path:
        """The interpreter that the commands of the package start."""
        return self.root / "python" / "bin" / "python3"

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
        if self.update or self.manager not in SOURCE_FILES:
            return True
        folder, names = SOURCE_FILES[self.manager]
        return any(folder.glob(names))

    def add_source_command(self) -> str | None:
        """What adds our source for the channel of this package; None where it is known."""
        if self.has_source:
            return None
        try:
            said = json.loads(manifest_path(self.release).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            said = {}
        # A candidate has no source of its own: its release comes from the usual one.
        nightly = said.get("channel") == "nightly"
        name = "kohakuterrarium" + ("-nightly" if nightly else "")
        return ADD_SOURCE[self.manager].format(name=name, site=SITE)

    def leave_source_commands(self) -> list[str]:
        """What takes our source out, unless another package of KT comes from it."""
        beside = [path.parent for path in self.root.parent.glob(f"*/{MARK}")]
        if self.manager not in SOURCE_FILES or beside != [self.root]:
            return []
        folder, names = SOURCE_FILES[self.manager]
        return [f"sudo rm {path}" for path in sorted(folder.glob(names))]

    def update_command(self) -> str:
        """The command that updates the package; empty when KT does not know it."""
        return self._filled(self.update or UPDATE.get(self.manager, ""))

    def repair_command(self) -> str:
        """The command that repairs the package; empty when KT does not know it."""
        return self._filled(self.repair or REPAIR.get(self.manager, ""))

    def remove_command(self) -> str:
        """The command that removes the package; empty when KT does not know it."""
        return self._filled(self.remove or REMOVE.get(self.manager, ""))

    def who_updates(self) -> str:
        """Who updates this KT and with which command, in English, for a program or a model."""
        command = self.update_command()
        by = f"installed by {self.called or 'an external package manager'}"
        return f"{by}, which also updates it" + (f": {command}" if command else "")

    def _filled(self, command: str) -> str:
        return command.replace("{package}", self.package)


def package_install(python: str | Path | None = None) -> PackageInstall | None:
    """The package that ``python`` (default: this interpreter) belongs to, if any."""
    # a venv links to its base interpreter: only the folder is resolved, not the link
    folder = Path(python or sys.executable).parent.resolve()
    for root in (folder.parent.parent, folder.parent, folder):
        if (found := _marked(root)) is not None:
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
    if not (isinstance(manager, str) and manager and isinstance(package, str)):
        return None
    told = {key: _one_line(said.get(key)) for key in SHOWN}
    manager, package = _one_line(manager), _one_line(package)
    if isinstance(home := said.get(HOME), str):
        return PackageInstall(manager, package, Path(home), copy=root, **told)
    return PackageInstall(manager, package, root, **told)


def _one_line(text: object) -> str:
    """``text`` as one line without signs that steer a terminal; empty for anything else."""
    if not isinstance(text, str):
        return ""
    return "".join(filter(str.isprintable, " ".join(text.split())))


def mark_copy(package: PackageInstall, copy: Path) -> None:
    """Say in ``copy`` that it belongs to ``package`` and where that lies: by the path that
    stays the same when the package is updated, where this process was started by it."""
    above = Path(sys.executable).parents
    home = next((one for one in above if one.resolve() == package.root), package.root)
    said = {"manager": package.manager, "package": package.package, HOME: str(home)}
    said |= {key: told for key in SHOWN if (told := getattr(package, key))}
    (copy / MARK).write_text(json.dumps(said) + "\n", encoding="utf-8")


def packed_release(root: Path | None = None) -> Path | None:
    """Return the newest-version release archive in ``root``, or in the shell's folder."""
    root = root or bundled_release_dir()
    if root is None:
        return None
    candidates = [
        p
        for p in sorted(root.glob("kohakuterrarium-*.tar.*"))
        if p.name.endswith(RELEASE_ARCHIVE_SUFFIXES)
    ]
    # Unparseable versions rank lowest; equal versions keep the name-sorted first.
    return max(
        candidates,
        key=lambda p: version_key(version_of_packed(p)) or (),
        default=None,
    )


def version_of_packed(tarball: Path) -> str:
    """Parse the release version from a bundled archive filename."""
    stem = tarball.name
    # Extensions are removed before splitting because platform tags contain dashes.
    for ext in RELEASE_ARCHIVE_SUFFIXES:
        if stem.endswith(ext):
            stem = stem[: -len(ext)]
            break
    parts = stem.split("-")
    if len(parts) >= 2 and parts[0] == "kohakuterrarium":
        return parts[1]
    return "bundled"


def package_version(package: PackageInstall) -> str:
    """The version that the package manager has put here; empty when the package is gone."""
    if package.in_place:
        return str(read_manifest(package.release).get("version") or "")
    tarball = packed_release(package.packed)
    return version_of_packed(tarball) if tarball is not None else ""


__all__ = [
    "MARK",
    "SOURCE_FILES",
    "PackageInstall",
    "mark_copy",
    "package_install",
    "package_version",
    "packed_release",
    "version_of_packed",
]
