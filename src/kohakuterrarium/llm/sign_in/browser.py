"""The browser of the person at this computer."""

import asyncio
import os
import sys
import webbrowser


def has_browser() -> bool:
    """Whether a browser opened from here appears before the user."""
    if os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY"):
        return False
    if sys.platform in ("win32", "darwin"):
        return True
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return False
    try:
        webbrowser.get()
    except webbrowser.Error:
        return False
    return True


async def open_page(url: str) -> None:
    """Open ``url`` without holding up the event loop while the browser starts."""
    await asyncio.to_thread(webbrowser.open, url)


__all__ = ["has_browser", "open_page"]
