"""The KT that runs on this computer already, for a command that would start another one."""

import asyncio
import sys
import time
from urllib.parse import urlsplit

from kohakuterrarium.cli.words import say
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.host_api import ports

httpx = deferred_module("httpx")
client = deferred("kohakuterrarium.utils.outside.clients:client")
has_browser = deferred("kohakuterrarium.llm.sign_in.browser:has_browser")
open_page = deferred("kohakuterrarium.llm.sign_in.browser:open_page")

USUAL_PORT = 8001
# A KT that is starting or ending does not answer for some seconds.
_PATIENCE_SECONDS = 10.0
_LOOK_SECONDS = 0.3


def page_open_here() -> str:
    """The address of the page of a KT of this user that a browser can open, or "".

    That of the desktop app opens only in its own window.
    """
    until = time.monotonic() + _PATIENCE_SECONDS
    shows: dict[int, bool] = {}
    while True:
        running = sorted(ports(), key=lambda port: (port != USUAL_PORT, port))
        for port in running:
            if port not in shows and (found := _shows_page(port)) is not None:
                shows[port] = found
            if shows.get(port):
                return _address(port)
        if all(port in shows for port in running) or time.monotonic() > until:
            return ""
        time.sleep(_LOOK_SECONDS)


def _address(port: int) -> str:
    return f"http://127.0.0.1:{port}"


def _shows_page(port: int) -> bool | None:
    """Whether the KT at ``port`` gives a browser its page; None while it is silent."""
    try:
        with client(base_url=_address(port), timeout=5) as http:
            answer = http.get("/")
    except httpx.HTTPError:
        return None
    html = answer.headers.get("content-type", "").startswith("text/html")
    return answer.is_success and html


def show_page(url: str) -> None:
    """Say that KT runs at ``url`` and open its page for a person at this computer."""
    print(say("KT runs already: {url}", url=url), flush=True)
    beside = f"kt web --port {(urlsplit(url).port or USUAL_PORT) + 1}"
    print(f"  {say('To start another one beside it: {command}', command=beside)}")
    if is_terminal(sys.stdout) and has_browser():
        asyncio.run(open_page(url))


__all__ = ["USUAL_PORT", "page_open_here", "show_page"]
