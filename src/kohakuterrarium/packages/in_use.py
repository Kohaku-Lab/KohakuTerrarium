"""Whose Python code this process has loaded that another version took the place of.

The digests of a package's code are noted before its first module is loaded. Linked
packages are the user's own work and do not count.
"""

import json
import os
import sys
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from kohakuterrarium.packages.fingerprint import code_digests
from kohakuterrarium.packages.libraries.in_use import versions_in_use
from kohakuterrarium.packages.libraries.place import library_folders, old_libraries
from kohakuterrarium.packages.locations import get_package_root, packages_dir
from kohakuterrarium.packages.manifest import _load_manifest
from kohakuterrarium.utils.file.look import resolved
from kohakuterrarium.utils.file.path import is_link

# An install writes beside the package first. What is older was left behind.
_INSTALLS_SECONDS = 600.0

_lock = threading.Lock()
# By package, the digest of each of its code files when its first module was loaded.
_loaded: dict[str, Future[dict[str, str]]] = {}
_reader = ThreadPoolExecutor(1, "kt-package-code")
# How often this process forgot the code of packages.
_forgotten = 0


def note_loading(path: Path) -> None:
    """Remember the code of the package that ``path`` belongs to, once; another thread
    reads its files."""
    inside = _inside(path, _folders())
    if inside is None or not inside.parts:
        return
    name = inside.parts[0]
    root = packages_dir() / name
    with _lock:
        if name not in _loaded and not is_link(root):
            _loaded[name] = _reader.submit(code_digests, root)


def old_code() -> dict[str, list[str]]:
    """The ``packages`` and ``libraries`` whose former code this process still runs
    (blocking)."""
    folder = packages_dir()
    with _lock:
        known = {
            name: reading
            for name, reading in _loaded.items()
            if (folder / name).is_dir() and not is_link(folder / name)
        }
    files = _loaded_files()
    found = []
    for name, reading in known.items():
        before = reading.result()
        used = files.get(name, set()) & before.keys()
        now = code_digests(folder / name) if used else {}
        if any(now.get(file) != before[file] for file in used):
            found.append(name)
    return {"packages": sorted(found), "libraries": old_libraries()}


def code_in_use(name: str) -> str:
    """Another text once this process runs the package ``name`` in another version, or
    with another version of one of its libraries (blocking)."""
    root = get_package_root(name)
    if root is None:
        return ""
    code: dict[str, str] = {}
    if (folder := packages_dir() / name).is_dir() and not is_link(folder):
        code = code_digests(folder)
        with _lock:
            reading = _loaded.get(name)
        before = reading.result() if reading is not None else {}
        used = _loaded_files().get(name, set()) & before.keys()
        code.update({file: before[file] for file in used})
    version = str(_load_manifest(root).get("version") or "")
    return json.dumps([version, code, versions_in_use(root)], sort_keys=True)


def forget_code() -> None:
    """Have every module of a package be loaded anew at its next use."""
    global _forgotten
    folders = _folders()
    with _lock:
        for name, module in list(sys.modules.items()):
            if _inside(_file_of(module), folders) is not None:
                del sys.modules[name]
        _loaded.clear()
        _forgotten += 1


def times_forgotten() -> int:
    """Another number once the code of packages was forgotten."""
    return _forgotten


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


def _loaded_files() -> dict[str, set[str]]:
    """The files of loaded modules of packages, by package."""
    folders = _folders()
    starts = tuple(os.path.normcase(os.path.normpath(one)) + os.sep for one in folders)
    found: dict[str, set[str]] = {}
    for module in list(sys.modules.values()):
        file = getattr(module, "__file__", None)
        if not isinstance(file, str):
            continue
        if not os.path.normcase(os.path.normpath(file)).startswith(starts):
            continue
        if (inside := _inside(Path(file), folders)) is not None:
            package, *rest = inside.parts
            found.setdefault(package, set()).add("/".join(rest))
    return found


def _folders() -> set[Path]:
    """The folder of the packages, as it is named and as it is on the disk."""
    folder = packages_dir()
    return {folder, resolved(folder)}


def _file_of(module: object) -> Path | None:
    file = getattr(module, "__file__", None)
    return Path(file) if isinstance(file, str) else None


def _inside(path: Path | None, folders: set[Path]) -> Path | None:
    if path is None:
        return None
    around = next((one for one in folders if path.is_relative_to(one)), None)
    return None if around is None else path.relative_to(around)


__all__ = [
    "changed_at",
    "code_in_use",
    "forget_code",
    "is_installing",
    "note_loading",
    "old_code",
    "times_forgotten",
]
