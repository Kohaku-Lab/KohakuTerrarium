"""Where the user of this computer keeps their things: Documents, Downloads, Desktop."""

import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path

if sys.platform == "win32":
    import winreg

# In the registry of Windows, which has the present place of a folder that was moved.
_SHELL = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
# Which home the user has that is logged in.
_LOGIN = "Volatile Environment"
_WINDOWS = {
    "Documents": "Personal",
    "Downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
    "Desktop": "Desktop",
}
_XDG = {
    "Documents": "XDG_DOCUMENTS_DIR",
    "Downloads": "XDG_DOWNLOAD_DIR",
    "Desktop": "XDG_DESKTOP_DIR",
}
_XDG_LINE = re.compile(r'^\s*(XDG_\w+_DIR)\s*=\s*"(.*)"\s*$', re.MULTILINE)


def own_folders() -> list[str]:
    """Those of the three that are there (requires blocking)."""
    home = Path.home()
    if sys.platform == "win32":
        moved = _of_windows()
    elif shared := os.environ.get("EXTERNAL_STORAGE", ""):
        # Android: what every app may see.
        moved = {"Documents": f"{shared}/Documents", "Downloads": f"{shared}/Download"}
    else:
        moved = _of_xdg(home)
    places = [Path(moved.get(name) or home / name) for name in _WINDOWS]
    # A desktop without such a folder has XDG name the home folder itself.
    return [str(one) for one in dict.fromkeys(places) if one != home and one.is_dir()]


def _of_windows() -> Mapping[str, str]:
    """Where they were moved; of a KT that was given another home nothing is."""
    found = {}
    own = _value(_LOGIN, "USERPROFILE")
    if own and os.path.normcase(own) != os.path.normcase(str(Path.home())):
        return found
    for name, value in _WINDOWS.items():
        if said := _value(_SHELL, value):
            found[name] = os.path.expandvars(said)
    return found


def _value(place: str, name: str) -> str:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, place) as key:
            return str(winreg.QueryValueEx(key, name)[0])
    except OSError:
        return ""


def _of_xdg(home: Path) -> Mapping[str, str]:
    config = os.environ.get("XDG_CONFIG_HOME") or home / ".config"
    try:
        text = (Path(config) / "user-dirs.dirs").read_text("utf-8")
    except (OSError, UnicodeDecodeError):
        return {}
    said = dict(_XDG_LINE.findall(text))
    return {
        name: said[key].replace("$HOME", str(home))
        for name, key in _XDG.items()
        if key in said
    }


__all__ = ["own_folders"]
