"""Chrome and Edge as the system has them, where their installers put them."""

import os
import sys
from pathlib import Path

CHANNELS = ("chrome", "msedge")
_WINDOWS = {
    "chrome": r"Google\Chrome\Application\chrome.exe",
    "msedge": r"Microsoft\Edge\Application\msedge.exe",
}
_WINDOWS_ROOTS = ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")
_MACOS = {
    "chrome": "Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "msedge": "Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
}
_LINUX = {
    "chrome": "/opt/google/chrome/chrome",
    "msedge": "/opt/microsoft/msedge/msedge",
}


def program_of(channel: str) -> Path | None:
    """The program of ``chrome`` or ``msedge``; ``None`` when it is not installed."""
    match sys.platform:
        case "win32":
            roots = filter(None, map(os.environ.get, _WINDOWS_ROOTS))
            places = [Path(root) / _WINDOWS[channel] for root in roots]
        case "darwin":
            places = [Path("/") / _MACOS[channel], Path.home() / _MACOS[channel]]
        case "linux":
            places = [Path(_LINUX[channel])]
        case _:
            places = []
    return next((place for place in places if place.is_file()), None)
