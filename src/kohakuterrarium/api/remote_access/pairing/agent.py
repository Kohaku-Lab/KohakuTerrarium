"""A short name for a device, from the browser it uses."""

import re

_SYSTEMS = (
    ("iPhone", "iPhone"),
    ("iPad", "iPad"),
    ("Android", "Android"),
    ("Windows", "Windows"),
    ("CrOS", "ChromeOS"),
    ("Macintosh", "Mac"),
    ("Linux", "Linux"),
)
# Order matters: most browsers also name the ones below them.
_BROWSERS = (
    (r"ktui", "ktui"),
    (r"Edg(A|iOS)?/", "Edge"),
    (r"OPR/|OPT/", "Opera"),
    (r"SamsungBrowser/", "Samsung Internet"),
    (r"Firefox/|FxiOS/", "Firefox"),
    (r"Chrome/|CriOS/", "Chrome"),
    (r"Safari/", "Safari"),
)


def device_name(user_agent: str) -> str:
    """``iPhone, Safari`` for the ``User-Agent`` of a browser or of ktui; may be empty."""
    system = next((name for mark, name in _SYSTEMS if mark in user_agent), "")
    browser = next(
        (name for mark, name in _BROWSERS if re.search(mark, user_agent)), ""
    )
    return ", ".join(part for part in (system, browser) if part)


__all__ = ["device_name"]
