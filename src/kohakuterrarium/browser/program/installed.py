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
_ELSEWHERE = {
    "darwin": {
        "chrome": "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "msedge": "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    },
    "linux": {
        "chrome": "/opt/google/chrome/chrome",
        "msedge": "/opt/microsoft/msedge/msedge",
    },
}


def program_of(channel: str) -> Path | None:
    """The program of ``chrome`` or ``msedge``; ``None`` when it is not installed."""
    if sys.platform == "win32":
        roots = filter(None, map(os.environ.get, _WINDOWS_ROOTS))
        places = [Path(root) / _WINDOWS[channel] for root in roots]
    else:
        named = _ELSEWHERE.get(sys.platform, {}).get(channel)
        places = [Path(named)] if named else []
    return next((place for place in places if place.is_file()), None)
