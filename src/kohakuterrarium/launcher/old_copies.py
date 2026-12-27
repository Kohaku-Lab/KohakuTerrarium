"""What this KT can do without in ``runtime/``: releases kept to go back to, those from
before a system package installed it, and libraries for another Python version. Listed
and removed for the user.
"""

import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from kohakuterrarium.launcher.keeping import remove_folder, spare_releases
from kohakuterrarium.launcher.package_install import (
    SOURCE_FILES,
    UPDATE,
    PackageInstall,
    package_install,
)
from kohakuterrarium.launcher.paths import (
    package_deps_prefix,
    terminal_dir,
    version_dir,
)
from kohakuterrarium.launcher.tree_ops import (
    clear_active_pointer,
    list_installed_versions,
    read_active_pointer,
)

RELEASE, KEPT, LIBRARIES = "release", "kept", "libraries"


@dataclass(frozen=True)
class OldCopy:
    """One folder; ``version`` is that of the release, or of the Python."""

    id: str
    kind: str
    version: str
    path: str
    bytes: int


def find_old_copies() -> list[OldCopy]:
    """Every folder KT can do without; reads the size of each file in them."""
    return [
        OldCopy(f"{kind}/{path.name}", kind, version, str(path), _size(path))
        for kind, version, path in _candidates()
    ]


def remove_old_copies(ids: list[str]) -> tuple[list[OldCopy], list[str]]:
    """Remove those of ``ids`` that are still unused; the new list and what stayed."""
    for one in _candidates():
        kind, _version, path = one
        if f"{kind}/{path.name}" in ids:
            remove_folder(path, lambda chosen=one: chosen in _candidates())
    pointer = read_active_pointer()
    if pointer is not None and not version_dir(pointer.version).exists():
        clear_active_pointer()
    left = find_old_copies()
    return left, [one.id for one in left if one.id in ids]


def describe_old_copies(copies: list[OldCopy]) -> dict:
    return {
        "items": [asdict(one) for one in copies],
        "bytes": sum(one.bytes for one in copies),
    }


def _candidates() -> list[tuple[str, str, Path]]:
    found = []
    package = package_install()
    if package is None:
        found = [(KEPT, spare.version, spare.path) for spare in spare_releases()]
    # the one-line install uses the releases too; the apps of winget and Homebrew also do
    elif _uses_them_alone(package) and not terminal_dir().is_dir():
        for release in list_installed_versions():
            path = version_dir(release.version)
            if path.is_dir() and not Path(__file__).resolve().is_relative_to(path):
                found.append((RELEASE, release.version, path))
    own = package_deps_prefix()
    for path in sorted(own.parent.glob("cp3*")):
        if path != own and path.is_dir():
            found.append((LIBRARIES, f"3.{path.name.removeprefix('cp3')}", path))
    return found


def _uses_them_alone(package: PackageInstall) -> bool:
    """Whether the app of ``package`` is the only one that this system can have."""
    if package.manager in UPDATE:
        return package.manager in SOURCE_FILES
    return sys.platform == "linux"


def _size(folder: Path) -> int:
    total = 0
    for root, _folders, files in os.walk(folder):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                continue
    return total


__all__ = ["OldCopy", "describe_old_copies", "find_old_copies", "remove_old_copies"]
