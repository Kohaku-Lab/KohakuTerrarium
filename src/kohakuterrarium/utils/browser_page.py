"""Open a page in the browser of the person at this computer."""

import os
import shutil
import subprocess
import sys
import webbrowser


class _Quiet(webbrowser.BackgroundBrowser):
    """One whose messages do not come into the terminal of KT."""

    def open(self, url: str, new: int = 0, autoraise: bool = True) -> bool:
        nowhere = dict.fromkeys(("stdin", "stdout", "stderr"), subprocess.DEVNULL)
        try:
            subprocess.Popen([self.name, url], start_new_session=True, **nowhere)
        except OSError:
            return False
        return True


def shown_in_browser(url: str) -> bool:
    """Open ``url``; False when no browser takes it. May block while one starts."""
    desktop = os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    if sys.platform.startswith("linux") and desktop and "BROWSER" not in os.environ:
        if opener := shutil.which("xdg-open"):
            webbrowser.register("kt-xdg-open", None, _Quiet(opener), preferred=True)
    try:
        return bool(webbrowser.open(url))
    except webbrowser.Error:
        return False


__all__ = ["shown_in_browser"]
