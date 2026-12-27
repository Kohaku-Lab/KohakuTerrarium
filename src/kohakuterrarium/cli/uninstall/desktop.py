"""What the window of the desktop app keeps outside of its own files."""

import os
import sys
from pathlib import Path

IDENTIFIER = "com.kohaku.terrarium"
APP = "KohakuTerrarium"
# In the profile of the browser in the window: text that was not sent and recordings.
_OF_A_PERSON = ("Local Storage", "IndexedDB")


def _of_windows(variable: str) -> Path:
    return Path(os.environ.get(variable) or Path.home()) / IDENTIFIER


def window_files(purge: bool = False) -> list[Path]:
    """Its start at login and what the window remembers; only what is there.

    On Windows only with ``purge``, for a person can want that back: see ``window_cache``.
    """
    home = Path.home()
    if sys.platform == "darwin":
        library = home / "Library"
        names = ("Application Support", "Caches", "WebKit", "Saved Application State")
        found = [library / "LaunchAgents" / f"{APP}.plist"]
        found += [library / name / IDENTIFIER for name in names]
        found.append(library / names[-1] / f"{IDENTIFIER}.savedState")
    elif sys.platform.startswith("linux"):
        config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
        data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
        cache = Path(os.environ.get("XDG_CACHE_HOME") or home / ".cache")
        found = [config / "autostart" / f"{APP}.desktop"]
        found += [folder / IDENTIFIER for folder in (config, data, cache)]
    else:
        found = [_of_windows("LOCALAPPDATA"), _of_windows("APPDATA")] if purge else []
    return [path for path in found if path.exists()]


def window_cache() -> list[Path]:
    """On Windows, what the browser in the window has written for itself."""
    if sys.platform != "win32":
        return []
    browser = _of_windows("LOCALAPPDATA") / "EBWebView"
    profile = browser / "Default"
    if not browser.is_dir():
        return []
    found = [path for path in browser.iterdir() if path != profile]
    if profile.is_dir():
        found += [path for path in profile.iterdir() if path.name not in _OF_A_PERSON]
    return sorted(found)


__all__ = ["window_cache", "window_files"]
