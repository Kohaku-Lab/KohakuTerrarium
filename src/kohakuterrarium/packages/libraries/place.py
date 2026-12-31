"""KT's own folder for the libraries of packages, as this process sees it.

Every process of KT may install into it. The others find what is new there when they
load the next module of a package. What a process has loaded stays as it is until it ends.
"""

import importlib
import importlib.metadata
import sys
import threading
from pathlib import Path

from kohakuterrarium.launcher.interpreter_mode import activate_package_deps
from kohakuterrarium.launcher.paths import package_deps_prefix, scheme_site_dirs
from kohakuterrarium.packages.libraries.replaced import drop_replaced
from kohakuterrarium.utils.file.look import once

_RELEASE = str(Path(__file__).resolve().parents[3])

_lock = threading.Lock()
# When each folder had changed last, as this process looked.
_seen: dict[str, int] = {}
# The version of each library when this process could have loaded it first.
_versions: dict[str, str] = {}


def library_folders() -> list[Path]:
    """Where the libraries of packages lie; not every one has to be there."""
    return scheme_site_dirs(package_deps_prefix())


def _changed_at() -> dict[str, int]:
    found = {}
    for folder in library_folders():
        try:
            found[str(folder)] = folder.stat().st_mtime_ns
        except OSError:
            continue
    return found


def see_new_libraries() -> None:
    """Make importable here what any KT put into the folder; does nothing without news."""
    once(("new libraries",), _see_new_libraries)


def _see_new_libraries() -> None:
    with _lock:
        now = _changed_at()
        if all(_seen.get(one) == at and one in sys.path for one, at in now.items()):
            return
        drop_replaced(map(Path, now))
        now = _changed_at()
        activate_package_deps(_RELEASE)
        importlib.invalidate_caches()
        for name, found in _installed().items():
            if name not in _versions or not is_loaded(found):
                _versions[name] = found.version
        _seen.update(now)


def old_libraries() -> list[str]:
    """The libraries that were loaded here in a version that is replaced (blocking)."""
    with _lock:
        return sorted(
            name
            for name, found in _installed().items()
            if _versions.get(name, found.version) != found.version and is_loaded(found)
        )


def _installed() -> dict[str, importlib.metadata.Distribution]:
    folders = [str(folder) for folder in library_folders() if folder.is_dir()]
    if not folders:
        return {}
    found = importlib.metadata.distributions(path=folders)
    return {one.name: one for one in found if one.name}


def is_loaded(found: importlib.metadata.Distribution) -> bool:
    """Whether this process has loaded a module of the library ``found``."""
    folder = Path(found.locate_file(""))
    tops = {file.parts[0].partition(".")[0] for file in found.files or ()}
    files = (getattr(sys.modules.get(top), "__file__", None) for top in tops)
    return any(file and Path(file).is_relative_to(folder) for file in files)


__all__ = ["is_loaded", "library_folders", "old_libraries", "see_new_libraries"]
