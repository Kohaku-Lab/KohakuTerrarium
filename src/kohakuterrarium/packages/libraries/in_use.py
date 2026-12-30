"""The versions of the libraries of packages that this process runs with."""

import threading
from collections.abc import Iterable
from pathlib import Path

from kohakuterrarium.errors import PackageError
from kohakuterrarium.packages.libraries.missing import distribution_of, wanted
from kohakuterrarium.packages.libraries.place import is_loaded, see_new_libraries
from kohakuterrarium.packages.manifest import named_libraries

_lock = threading.Lock()
# The version of each library when this process could have loaded it first.
_versions: dict[str, str] = {}
_noted: set[Path] = set()


def note_libraries(root: Path) -> None:
    """Remember the versions that the package at ``root`` begins with, once (blocking)."""
    if root not in _noted:
        _noted.add(root)
        versions_in_use(root)


def versions_in_use(root: Path) -> dict[str, str]:
    """The version of each library the package at ``root`` names, "" for one that is not
    here (blocking). One that is loaded has the version it was loaded in."""
    see_new_libraries()
    with _lock:
        return {need.name: _version_of(need.name) for need in wanted(_named(root))}


def _named(root: Path) -> Iterable[str]:
    try:
        return named_libraries(root)
    except PackageError:
        # The list of packages says that it cannot be read.
        return ()


def _version_of(name: str) -> str:
    found = distribution_of(name)
    now = found.version if found is not None else ""
    if _versions.get(name, now) == now or found is None or not is_loaded(found):
        _versions[name] = now
    return _versions[name]


__all__ = ["note_libraries", "versions_in_use"]
