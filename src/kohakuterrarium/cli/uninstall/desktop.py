"""What the window of the desktop app keeps outside of its own files on macOS and Linux.

On Windows the uninstaller of the app removes it.
"""

import os
import sys
from pathlib import Path

IDENTIFIER = "com.kohaku.terrarium"
APP = "KohakuTerrarium"


def window_files() -> list[Path]:
    """Its start at login and what the window remembers; only what is there."""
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
        found = []
    return [path for path in found if path.exists()]


__all__ = ["window_files"]
