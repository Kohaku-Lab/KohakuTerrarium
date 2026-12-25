"""``kt web`` where a KT of this user runs already: its page instead of a second server."""

import argparse
import time
from typing import Any

from kohakuterrarium.cli.words import say
from kohakuterrarium.hosting.desktop_launch import PAGE_PATH, home_url, launch_url
from kohakuterrarium.hosting.installs.version import get_package_version
from kohakuterrarium.llm.sign_in.browser import has_browser
from kohakuterrarium.utils.browser_page import shown_in_browser
from kohakuterrarium.utils.config_dir import START_LOCK, server_run_dir, with_home
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.file.computer import cannot_lock
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network.host_api import ports

httpx = deferred_module("httpx")
_ask = deferred("kohakuterrarium.terminal.ktui.remote.servers:ask")

logger = get_logger(__name__)

_USUAL_PORT = 8001
# A KT that is starting or ending does not answer for some seconds at its port.
_PATIENCE_SECONDS = 10.0
# One that is just being started has announced no port for some seconds.
_START_SECONDS = 60.0
_LOOK_SECONDS = 0.3
# Held for its whole life by the ``kt web`` that found no other KT.
_first: FileLock | None = None


def opened_running(args: argparse.Namespace) -> bool:
    """Open the page of the KT that runs; False when a server is asked for by its port or
    address or without a page, or none runs."""
    global _first
    if args.port is not None or args.host is not None or args.dev:
        return False
    pages: dict[int, str] = {}
    seen: dict[int, float] = {}
    since = time.monotonic()
    while True:
        starting = not _is_first()
        running = sorted(ports(), key=lambda port: (port != _USUAL_PORT, port))
        for port in running:
            if port not in pages and (page := _page(port)) is not None:
                pages[port] = page
            if page := pages.get(port):
                if _first is not None:
                    _first.release()
                    _first = None
                _tell(port, page)
                return True
        now = time.monotonic()
        silent = [seen.setdefault(port, now) for port in running if port not in pages]
        if running:
            over = all(now - first > _PATIENCE_SECONDS for first in silent)
        else:
            over = not starting or now - since > _START_SECONDS
        if over:
            return False
        time.sleep(_LOOK_SECONDS)


def _is_first() -> bool:
    """Whether no other KT is being started; from then on this one is."""
    global _first
    lock = _first or FileLock(server_run_dir() / "web.lock")
    try:
        lock.acquire()
        _first = lock
        return not FileLock(server_run_dir() / START_LOCK).is_taken()
    except FileLockBusy:
        # On a share without locks nobody holds it.
        return cannot_lock(server_run_dir()) is not None
    except OSError as exc:
        logger.debug("no look at other starts", error=str(exc))
        return True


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
    if has_browser() and shown_in_browser(page):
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
