"""``kt web`` where a KT of this user runs already: its page instead of a second server."""

import argparse
import time
import webbrowser
from typing import Any

from kohakuterrarium.cli.version import get_package_version
from kohakuterrarium.cli.words import say
from kohakuterrarium.llm.sign_in.browser import has_browser
from kohakuterrarium.utils.config_dir import with_home
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.desktop_launch import PAGE_PATH, home_url, launch_url
from kohakuterrarium.utils.host_api import ports

httpx = deferred_module("httpx")
_ask = deferred("kohakuterrarium.builtins.ktui.servers:ask")

_USUAL_PORT = 8001
# A KT that is starting or ending does not answer for some seconds.
_PATIENCE_SECONDS = 10.0
_LOOK_SECONDS = 0.3


def opened_running(args: argparse.Namespace) -> bool:
    """Open the page of the KT that runs; False when a server is asked for by its port or
    address or without a page, or none runs."""
    if args.port is not None or args.host is not None or args.dev:
        return False
    pages: dict[int, str] = {}
    until = time.monotonic() + _PATIENCE_SECONDS
    while True:
        running = sorted(ports(), key=lambda port: (port != _USUAL_PORT, port))
        for port in running:
            if port not in pages and (page := _page(port)) is not None:
                pages[port] = page
            if page := pages.get(port):
                _tell(port, page)
                return True
        if pages.keys() >= set(running) or time.monotonic() > until:
            return False
        time.sleep(_LOOK_SECONDS)


def _page(port: int) -> str | None:
    """The address that opens the page of the KT at ``port``, "" when it has none; None
    while it is silent."""
    try:
        with _ask(home_url(port)) as http:
            answer = http.get("/")
            shown = answer.headers.get("content-type", "").startswith("text/html")
            if not (answer.is_success and shown):
                return ""
            if not http.auth.headers:
                return home_url(port)
            given = http.post(PAGE_PATH)
            return launch_url(port, given.raise_for_status().json()["token"])
    except httpx.TransportError:
        return None
    except (httpx.HTTPError, KeyError, ValueError):
        return ""


def _tell(port: int, page: str) -> None:
    print(say("KT runs already at {url}", url=home_url(port)))
    if has_browser() and _shown(page):
        print(f"  {say('Its page opens in the browser.')}")
    elif page != home_url(port):
        # The address works once.
        print(f"  {say('Open this address: {url}', url=page)}")
    _tell_version(port)
    second = say(
        "To start another one beside it: {command}",
        command=with_home(f"kt web --port {port + 1}"),
    )
    print(f"  {second}")


def _shown(page: str) -> bool:
    try:
        return bool(webbrowser.open(page))
    except webbrowser.Error:
        return False


def _tell_version(port: int) -> None:
    """Say so when it is another KT than the one installed."""
    running, installed = _version(port), get_package_version()
    if running and running != installed:
        other = "It is KT {running}; installed is {installed}."
        print(f"  {say(other, running=running, installed=installed)}")


def _version(port: int) -> Any:
    try:
        with _ask(home_url(port)) as http:
            told = http.get("/api/configs/server-info/diagnostics")
            return told.raise_for_status().json().get("version")
    except (httpx.HTTPError, ValueError):
        return None


__all__ = ["opened_running"]
