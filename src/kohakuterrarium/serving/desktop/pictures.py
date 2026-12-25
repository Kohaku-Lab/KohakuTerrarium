"""Pictures of the page: saved where the user says, or shown in a window of their own."""

import base64
import binascii
import re
from html import escape
from pathlib import Path
from typing import Any

from kohakuterrarium.serving.desktop.palette import BACKGROUND, DARK_BACKGROUND
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

IMAGE_TYPE = re.compile(r"image/[A-Za-z0-9.+-]+")
MAX_TITLE_CHARS = 200
SIDES = (200, 8000)
PAGE = """<!doctype html>
<meta charset="utf-8">
<title>{title}</title>
<style>
  html {{ height: 100%; background: {background}; }}
  body {{ margin: 0; min-height: 100%; display: grid; place-items: center; cursor: zoom-in; }}
  img {{ display: block; max-width: 100vw; max-height: 100vh; }}
  body.full {{ cursor: zoom-out; }}
  body.full img {{ max-width: none; max-height: none; }}
</style>
<body onclick="this.classList.toggle('full')"><img alt="{title}"></body>
"""


def _side(value: Any, usual: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return usual
    return int(min(max(value, SIDES[0]), SIDES[1]))


class Pictures:
    """Saves the pictures the page hands over, and keeps the windows that show one."""

    def __init__(self, window: Any, webview: Any) -> None:
        self._window = window
        self._webview = webview
        self._open: list[Any] = []

    def attach(self) -> None:
        """Let the page call both operations; the picture windows close with its window."""
        self._window.expose(self.save_picture, self.open_picture_window)
        self._window.events.closed += self._close_all

    def save_picture(self, spec: dict[str, Any]) -> dict[str, Any]:
        """Ask where to save ``{fileName, data}`` (base64) and write it there."""
        try:
            data = base64.b64decode(spec["data"], validate=True)
        except (KeyError, TypeError, ValueError, binascii.Error):
            return {"ok": False, "error": "no picture"}
        chosen = self._window.create_file_dialog(
            self._webview.FileDialog.SAVE, save_filename=str(spec.get("fileName") or "")
        )
        if not chosen:
            return {"ok": False, "cancelled": True}
        try:
            Path(chosen if isinstance(chosen, str) else chosen[0]).write_bytes(data)
        except OSError as exc:
            return {"ok": False, "error": exc.strerror or str(exc)}
        return {"ok": True}

    def open_picture_window(self, spec: dict[str, Any]) -> bool:
        """Show ``{title, type, data, dark, width, height}`` in a window of its own."""
        media_type, data = str(spec.get("type")), str(spec.get("data") or "")
        if not IMAGE_TYPE.fullmatch(media_type) or not re.fullmatch(
            r"[A-Za-z0-9+/]+={0,2}", data
        ):
            return False
        title = str(spec.get("title") or "")[:MAX_TITLE_CHARS]
        background = DARK_BACKGROUND if spec.get("dark") else BACKGROUND
        window = self._webview.create_window(
            title,
            html=PAGE.format(title=escape(title), background=background),
            width=_side(spec.get("width"), 900),
            height=_side(spec.get("height"), 700),
            background_color=background,
        )

        def show() -> None:
            # A page as large as a picture does not load as HTML on Windows.
            address = f"data:{media_type};base64,{data}"
            window.evaluate_js(f"void (document.images[0].src = '{address}')")

        def closed() -> None:
            if window in self._open:
                self._open.remove(window)

        self._open.append(window)
        window.events.loaded += show
        window.events.closed += closed
        return True

    def _close_all(self) -> None:
        for window in list(self._open):
            try:
                window.destroy()
            except Exception as exc:
                logger.debug("A picture window was gone already", error=str(exc))
