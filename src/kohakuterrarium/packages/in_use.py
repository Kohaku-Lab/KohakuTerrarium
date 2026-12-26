"""Whose Python code this process has loaded that another version took the place of.

The digests of a package's code are noted before its first module is loaded. Linked
packages are the user's own work and do not count.
"""

import sys
import threading
import time
from pathlib import Path

from kohakuterrarium.packages.fingerprint import code_digests
from kohakuterrarium.packages.libraries.place import library_folders, old_libraries
from kohakuterrarium.packages.locations import packages_dir
from kohakuterrarium.utils.file.path import is_link

# An install writes beside the package first. What is older was left behind.
_INSTALLS_SECONDS = 600.0

_lock = threading.Lock()
# By package, the digest of each of its code files when its first module was loaded.
_loaded: dict[str, dict[str, str]] = {}


def note_loading(path: Path) -> None:
    """Remember the code of the package that ``path`` belongs to, once (reads its files)."""
    folder = packages_dir()
    try:
        name = path.relative_to(folder).parts[0]
    except (ValueError, IndexError):
        return
    with _lock:
        if name not in _loaded and not is_link(folder / name):
            _loaded[name] = code_digests(folder / name)


def old_code() -> dict[str, list[str]]:
    """The ``packages`` and ``libraries`` whose former code this process still runs
    (blocking)."""
    folder = packages_dir()
    with _lock:
        known = {
            name: before
            for name, before in _loaded.items()
            if (folder / name).is_dir() and not is_link(folder / name)
        }
    files = _loaded_files(folder)
    found = []
    for name, before in known.items():
        used = files.get(name, set()) & before.keys()
        now = code_digests(folder / name) if used else {}
        if any(now.get(file) != before[file] for file in used):
            found.append(name)
    return {"packages": sorted(found), "libraries": old_libraries()}


def forget_code() -> None:
    """Have every module of a package be loaded anew at its next use."""
    folder = packages_dir()
    with _lock:
        for name, module in list(sys.modules.items()):
            if _inside(module, folder) is not None:
                del sys.modules[name]
        _loaded.clear()


def changed_at() -> tuple[int, ...]:
    """Another value once a package or a library was installed, updated or removed."""
    return tuple(map(_time_of, (packages_dir(), *library_folders())))


def is_installing() -> bool:
    """Whether a package is being put into place at this moment."""
    folder = packages_dir()
    now = time.time()
    return folder.is_dir() and any(
        ".tmp-" in entry.name and now - _time_of(entry) / 1e9 < _INSTALLS_SECONDS
        for entry in folder.iterdir()
    )


def _time_of(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return 0


def _loaded_files(folder: Path) -> dict[str, set[str]]:
    """The files of loaded modules in ``folder``, by package."""
    found: dict[str, set[str]] = {}
    for module in list(sys.modules.values()):
        if (inside := _inside(module, folder)) is not None:
            package, *rest = inside.parts
            found.setdefault(package, set()).add("/".join(rest))
    return found


def _inside(module: object, folder: Path) -> Path | None:
    file = getattr(module, "__file__", None)
    if not isinstance(file, str):
        return None
    try:
        return Path(file).relative_to(folder)
    except ValueError:
        return None


__all__ = ["changed_at", "forget_code", "is_installing", "note_loading", "old_code"]
