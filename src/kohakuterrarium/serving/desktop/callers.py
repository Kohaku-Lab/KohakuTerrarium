"""Who may call what a desktop window offers its page: the page of KT on top, nobody else.

pywebview hands every message of a window on, whichever page or frame sent it. Here each one
is first asked about in the page on top (``own_call.js``), which knows its own calls.
"""

import json
import secrets
import threading
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.serving.desktop.links import AppLinks
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_MOST_TOLD = 50
_QUESTION = Path(__file__).with_name("own_call.js")


class OwnCalls:
    """Takes the place of pywebview's ``js_bridge_call`` for all windows of the process."""

    def __init__(self, hand_on: Any) -> None:
        self._hand_on = hand_on
        self._question = _QUESTION.read_text(encoding="utf-8")
        self.windows: dict[Any, AppLinks] = {}
        # What was left out and told in the log; a page may ask without end.
        self._told: set[str] = set()

    def __call__(self, window: Any, name: str, param: Any, number: str) -> None:
        links = self.windows.get(window)
        if links is None:
            self._hand_on(window, name, param, number)
            return
        # The page answers on the thread that brought the call.
        threading.Thread(
            target=self._ask_first,
            args=(window, links.home, name, param, number),
            daemon=True,
            name="desktop-call",
        ).start()

    def _ask_first(
        self, window: Any, home: str | None, name: str, param: Any, number: str
    ) -> None:
        try:
            own = bool(home) and self._is_own(window, home, name, number)
        except Exception as exc:
            logger.warning("The page cannot be asked", call=name, error=repr(exc))
            return
        if own:
            self._hand_on(window, name, param, number)
        elif name not in self._told and len(self._told) < _MOST_TOLD:
            self._told.add(name)
            logger.warning("A call that is not of KT's page was left out", call=name)

    def _is_own(self, window: Any, home: str, name: str, number: str) -> bool:
        address = urlsplit(home)
        nonce = secrets.token_urlsafe(16)
        script = self._question
        for place, value in {
            "__HOME__": f"{address.scheme}://{address.netloc}",
            "__NAME__": name,
            "__ID__": str(number),
            "__NONCE__": nonce,
        }.items():
            script = script.replace(place, json.dumps(value))
        return window.run_js(script) == nonce


def only_own_page(webview: Any, window: Any, links: AppLinks) -> None:
    """Have ``window`` answer only the page of KT at the address of ``links``.

    To be called before the windows are shown, when pywebview takes over its parts.
    """
    calls = webview.util.js_bridge_call
    if not isinstance(calls, OwnCalls):
        calls = webview.util.js_bridge_call = OwnCalls(calls)
    calls.windows[window] = links


__all__ = ["OwnCalls", "only_own_page"]
