"""KT's own folder for the libraries of packages, as this process sees it.

Every process of KT may install into it. The others find what is new there when they
load the next module of a package.
"""

import importlib
import sys
import threading
from pathlib import Path

from kohakuterrarium.launcher.interpreter_mode import activate_package_deps
from kohakuterrarium.launcher.paths import package_deps_prefix, scheme_site_dirs

_RELEASE = str(Path(__file__).resolve().parents[3])

_lock = threading.Lock()
# When each folder had changed last, as this process looked.
_seen: dict[str, int] = {}


def see_new_libraries() -> None:
    """Make importable here what any KT put into the folder; does nothing without news."""
    with _lock:
        now = {}
        for folder in scheme_site_dirs(package_deps_prefix()):
            try:
                now[str(folder)] = folder.stat().st_mtime_ns
            except OSError:
                continue
        if all(_seen.get(one) == at and one in sys.path for one, at in now.items()):
            return
        activate_package_deps(_RELEASE)
        importlib.invalidate_caches()
        _seen.update(now)


__all__ = ["see_new_libraries"]
