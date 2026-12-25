"""End a creature's browser in every way it can end, and look for processes it left.

The processes are looked at from outside with ``psutil``, by the time each began.
"""

import argparse
import asyncio
import contextlib
import http.server
import subprocess
import sys
import threading
from collections.abc import Awaitable, Callable
from pathlib import Path

import psutil
from local_server import LocalServer
from report import Report

from kohakuterrarium.browser.errors import BrowserError
from kohakuterrarium.browser.kept.session import kept_session
from kohakuterrarium.browser.options import BrowserOptions
from kohakuterrarium.browser.session.assembly import BrowserSession

# How long processes may take to end after KT says that the browser is closed.
AFTER_S = 5.0
PAGE = b"<!doctype html><title>Trial</title><h1>A page</h1><canvas></canvas>"
READY = "ready"


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, *_words) -> None:
        pass


def session_in(account: Path) -> BrowserSession:
    options = BrowserOptions(nav_timeout_s=8.0, action_timeout_s=3.0)
    return kept_session(account, lambda: True, options)


def of_browser(account: Path) -> list[psutil.Process]:
    """What runs below this process, and whatever names the folder of the logins."""
    found = set(psutil.Process().children(recursive=True))
    for one in psutil.process_iter():
        try:
            if str(account) in " ".join(one.cmdline()):
                found.add(one)
        except psutil.Error:
            continue
    return [one for one in found if _runs(one) and one.pid != psutil.Process().pid]


def _runs(one: psutil.Process) -> bool:
    try:
        return one.is_running() and one.status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


def _told(one: psutil.Process) -> str:
    try:
        words = one.cmdline()
        kind = next((word for word in words if word.startswith("--type=")), "")
        return f"{one.pid} {one.name()} {kind}".strip()
    except psutil.Error:
        return str(one.pid)


async def none_is_left(were: list[psutil.Process]) -> dict:
    until = asyncio.get_running_loop().time() + AFTER_S
    while left := [one for one in were if _runs(one)]:
        if asyncio.get_running_loop().time() > until:
            raise AssertionError(f"still running: {[_told(one) for one in left]}")
        await asyncio.sleep(0.1)
    return {"ended": len(were)}


class Trial:
    def __init__(self, out: Path, address: str) -> None:
        self.report = Report(out / "browser")
        self.account = (out / "browser-account").resolve()
        self.address = address
        self.sessions: list[BrowserSession] = []

    def _session(self) -> BrowserSession:
        self.sessions.append(session_in(self.account))
        return self.sessions[-1]

    async def _open(self) -> tuple[BrowserSession, list[psutil.Process], int]:
        """A creature's browser on a page: its processes, and the one of the browser itself."""
        session = self._session()
        await session.navigate(self.address)
        main = (await session.process_ids())[0]
        were = of_browser(self.account)
        helpers = [one for one in were if one.pid != main]
        assert main in {one.pid for one in were} and len(helpers) >= 3, were
        return session, were, main

    async def closed(self) -> dict:
        session, were, _main = await self._open()
        await session.close()
        return await none_is_left(were)

    async def hangs(self) -> dict:
        """The browser answers nothing any more, so KT kills it."""
        session, were, main = await self._open()
        psutil.Process(main).suspend()
        try:
            await session.navigate(self.address + "again")
        except BrowserError as fault:
            said = str(fault)
        else:
            raise AssertionError("a browser that stands still opened a page")
        told = await none_is_left(were)
        await session.navigate(self.address)
        await session.close()
        return {**told, "said": said}

    async def helpers_linger(self) -> dict:
        """The browser is killed from outside, and its helpers do not end by themselves."""
        session, were, main = await self._open()
        helpers = [psutil.Process(one) for one in await session.process_ids()][1:]
        for one in helpers:
            one.suspend()
        psutil.Process(main).kill()
        await asyncio.sleep(1)
        await session.close()
        return {**await none_is_left(were), "stood still": len(helpers)}

    async def next_after_a_kill(self) -> dict:
        """The browser is killed from outside, and the creature goes on in a new one."""
        session, were, main = await self._open()
        psutil.Process(main).kill()
        await asyncio.sleep(1)
        await session.navigate(self.address)
        told = await none_is_left(were)
        now = of_browser(self.account)
        await session.close()
        await none_is_left(now)
        return told

    async def kt_is_killed(self) -> dict:
        """KT itself is killed; the next one opens the same logins and leaves nothing."""
        words = [sys.executable, __file__, "--hold", self.address]
        other = subprocess.Popen(
            [*words, "--out", str(self.report.folder.parent)],
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            line = await asyncio.wait_for(asyncio.to_thread(other.stdout.readline), 60)
            assert line.strip() == READY, line
            were = of_browser(self.account)
        finally:
            other.kill()
            await asyncio.to_thread(other.wait)
        session = self._session()
        await session.navigate(self.address)
        told = await none_is_left(were)
        await session.close()
        return told

    async def run(self) -> int:
        checks: dict[str, Callable[[], Awaitable[dict]]] = {
            "a closed browser leaves nothing": self.closed,
            "one that hangs is killed whole": self.hangs,
            "helpers that linger are ended": self.helpers_linger,
            "the next browser after a kill": self.next_after_a_kill,
            "what a killed KT left": self.kt_is_killed,
        }
        for name, does in checks.items():
            await self.report.check(name, does, limit=120.0)
            for session in self.sessions:
                await session.close()
            for one in of_browser(self.account):
                with contextlib.suppress(psutil.Error):
                    one.kill()
        return self.report.failed


async def hold(account: Path, address: str) -> None:
    session = session_in(account)
    await session.navigate(address)
    print(READY, flush=True)
    await asyncio.sleep(600)


def main() -> None:
    words = argparse.ArgumentParser(description=__doc__)
    words.add_argument("--out", type=Path, required=True)
    words.add_argument("--hold", metavar="ADDRESS", help="only keep a browser open")
    said = words.parse_args()
    if said.hold:
        account = (said.out / "browser-account").resolve()
        asyncio.run(hold(account, said.hold))
        return
    server = LocalServer(0, Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}/"
    sys.exit(asyncio.run(Trial(said.out, address).run()))


if __name__ == "__main__":
    main()
