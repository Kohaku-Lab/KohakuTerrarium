"""What a user sees of a creature's browser: KT's own Chromium, Chrome and Edge.

The user writes in TextEdit meanwhile, then opens their own Chrome or Edge, follows a link
from another program and quits it. Each browser is tried as it is started today, and Chrome
and Edge also as an app of another name (``own_app.py``).

With ``--here`` it runs on a Mac of a person, in the desktop of whoever starts it, and ends
only programs it opened. Without the permissions of macOS nobody writes meanwhile, and the
Dock and pictures of the monitor are left out.
"""

import argparse
import asyncio
import contextlib
import http.server
import importlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path
from unittest import mock

import own_app
import psutil
from local_server import LocalServer
from questions import answer_all
from report import Report, only_on_a_runner, photograph
from watching import Watch, apps, front, in_dock, told_of_apps

from kohakuterrarium.browser.driver.playwright import PlaywrightDriver
from kohakuterrarium.browser.kept import window as kept_window
from kohakuterrarium.browser.kept.browser import KeptBrowser
from kohakuterrarium.browser.kept.driver import KeptDriver
from kohakuterrarium.browser.options import BrowserOptions
from kohakuterrarium.browser.program.here import CHROMIUM, PROGRAM
from kohakuterrarium.browser.session.assembly import BrowserSession
from kohakuterrarium.computer.macos.hand.system import processes, rights, windows
from kohakuterrarium.computer.macos.hand.system.access import Element

INSTALLED = {
    "chrome": Path("/Applications/Google Chrome.app"),
    "msedge": Path("/Applications/Microsoft Edge.app"),
}
PROFILES = {
    "chrome": "Library/Application Support/Google/Chrome",
    "msedge": "Library/Application Support/Microsoft Edge",
}
WAYS = {
    "linked": own_app.linked,
    "linked and signed": own_app.linked_signed,
    "whole copy": own_app.whole,
}
TEXTEDIT = Path("/System/Applications/TextEdit.app")
TYPED = "abcdefghijklmnopqrstuvwxyz"
WINDOW_S, LINK_S = 20.0, 12.0
PAGE = b"""<!doctype html><meta charset="utf-8"><title>Trial page</title><h1>A page</h1>
<button onclick="this.textContent = 'clicked'">press</button>
<a href="/second" target="_blank">second</a>
<button onclick="open('/popup', 'p', 'width=400,height=300')">popup</button>
<a href="/file" download="file.txt">file</a>"""


class Site:
    """The page of the trial; ``asked`` are the paths and the browsers that came."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, str]] = []
        asked = self.asked

        class Answers(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                asked.append((self.path, self.headers.get("User-Agent", "")))
                self.send_response(200)
                if self.path.startswith("/signs-in"):
                    self.send_header("Set-Cookie", "who=ann; Max-Age=90000")
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                known = "who=ann" in self.headers.get("Cookie", "")
                self.wfile.write(PAGE + (b"<p>Hello Ann</p>" if known else b""))

            def log_message(self, *_words) -> None:
                pass

        server = LocalServer(0, Answers)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.address = f"http://127.0.0.1:{server.server_port}"


class One:
    """The one browser of this computer that is tried, at ``path``."""

    def __init__(self, name: str, path: Path) -> None:
        self.name, self.path = name, path

    def usable(self) -> list[str]:
        return [self.name]

    def path_of(self, name: str) -> Path | None:
        return self.path if name == self.name else None


class User:
    """Writes in TextEdit, and has a Chrome and an Edge with a profile of their own."""

    def __init__(self, folder: Path) -> None:
        self._folder, self._letters = folder, 0

    def begin(self) -> None:
        for profile in PROFILES.values():
            folder = Path.home() / profile
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "First Run").touch()
        self.write_on()

    def write_on(self) -> None:
        """TextEdit with an empty letter in front."""
        self._letters += 1
        letter = self._folder / f"letter-{self._letters}.txt"
        letter.write_text("")
        subprocess.run(["/usr/bin/open", "-a", str(TEXTEDIT), str(letter)], timeout=60)
        time.sleep(2)

    @staticmethod
    def written() -> str:
        """What stands in the letter that is in use."""
        for process in processes.running_from(str(TEXTEDIT)):
            used = Element.of(process).child("AXFocusedUIElement")
            if used is not None:
                return str(used.get("AXValue") or "")
        return ""

    @staticmethod
    def theirs(app: Path) -> set[int]:
        """The app as this user started it, and neither the creature nor another account."""
        ours = {one.pid for one in psutil.Process().children(recursive=True)}
        return {
            process
            for process in processes.running_from(str(app)) - ours
            if _account(process) == os.getuid()
        }

    def windows_of(self, app: Path) -> list[tuple]:
        """Its windows for work."""
        theirs = self.theirs(app)
        return [
            (w.process, w.title, w.box)
            for w in windows.on_screen()
            if w.layer == 0 and w.process in theirs and w.box[2] > 300
        ]

    @staticmethod
    def opens(app: Path, *address: str) -> None:
        """What a click on its icon does, or on a link in another program."""
        subprocess.run(["/usr/bin/open", "-a", str(app), *address], timeout=60)

    def quits(self, app: Path) -> list[bool]:
        """What Quit in the Dock does to each of theirs."""
        return [processes.ask_to_quit(process) for process in self.theirs(app)]

    def end(self, app: Path) -> None:
        """Whatever became of it, nothing of the user's browser is left."""
        for process in self.theirs(app):
            with contextlib.suppress(psutil.Error):
                psutil.Process(process).kill()


def _account(process: int) -> int:
    try:
        return psutil.Process(process).uids().real
    except psutil.Error:
        return -1


async def until(holds: Callable[[], object], seconds: float) -> tuple[object, float]:
    """The first true answer within ``seconds``, or the last one, and when it came."""
    began = time.monotonic()
    while True:
        found = await asyncio.to_thread(holds)
        took = round(time.monotonic() - began, 1)
        if found or took > seconds:
            return found, took
        await asyncio.sleep(0.2)


class Creature:
    """A session on the kept browser, as the ``browser`` tools use it."""

    def __init__(self, out: Path, program: One) -> None:
        self.kept = KeptBrowser(out / "browser-logins", PlaywrightDriver(), program)
        self.downloads = out / "browser-downloads"
        self.session: BrowserSession | None = None

    async def works(self, site: Site) -> dict:
        """Open a page, click, open a tab, a popup and a second page, download, look."""
        if self.session is None:
            driver = KeptDriver(lambda: self.kept, None, lambda: True)
            self.session = BrowserSession(
                BrowserOptions(),
                driver=driver,
                proxy_factory=driver.proxy,
                downloads_dir=str(self.downloads),
            )
        session, began = self.session, time.monotonic()
        text = (await session.navigate(f"{site.address}/creature")).text
        first = round(time.monotonic() - began, 1)
        tab = text.partition("[")[2].partition("]")[0]
        for role, name in (
            ("button", "press"),
            ("link", "second"),
            ("button", "popup"),
        ):
            await session.tab_select(tab)
            await session.act([{"action": "click", "role": role, "name": name}])
        await session.tab_new(f"{site.address}/third")
        await session.tab_select(tab)
        await session.act([{"action": "click", "role": "link", "name": "file"}])
        picture = await session.screenshot()
        await asyncio.sleep(1)
        return {
            "first page after s": first,
            "tabs": len((await session.tabs_list()).meta.get("tabs", [])),
            "clicked": "clicked" in (await session.snapshot()).text,
            "files": sorted(one.name for one in self.downloads.glob("*")),
            "picture": bool(picture),
            "knows the login": "Hello Ann" in text,
        }

    async def ends(self) -> None:
        session, self.session = self.session, None
        if session is not None:
            await session.close()
        await self.kept.close()


class Trial:
    def __init__(self, out: Path) -> None:
        self.report = Report(out / "hidden-browser")
        self.out = self.report.folder
        # profiles and copies of apps are too large for what is kept of the run
        self.work = Path(tempfile.mkdtemp(prefix="hidden-browser-")).resolve()
        self.site, self.user = Site(), User(self.work)
        (self.out / "apps-at-the-start.txt").write_text(told_of_apps())
        # what this Mac allows: input and the Dock, and pictures of the monitor
        self.reaches, self.sees = rights.may_reach(), rights.may_see()
        self.report.facts["allowed"] = {"reach": self.reaches, "see": self.sees}
        self.report.facts["dock"] = in_dock()

    async def check(self, name: str, does) -> object:
        return await self.report.check(name, does, self.picture, 240.0)

    async def picture(self, name: str) -> None:
        if self.sees:
            await asyncio.to_thread(photograph, self.out / f"{name}.png")

    async def watched(self, does) -> dict:
        """Do it while the user writes, and say what the user saw of it."""
        await asyncio.to_thread(self.user.write_on)
        with Watch() as watch:
            over = threading.Event()

            def writes() -> None:
                if not self.reaches:
                    return
                person = importlib.import_module("person")
                for letter in TYPED * 20:
                    if over.is_set():
                        return
                    person.write(letter)
                    self.sent += letter
                    time.sleep(0.12)

            self.sent = ""
            writing = asyncio.create_task(asyncio.to_thread(writes))
            try:
                said = await does()
            finally:
                over.set()
                await writing
                await asyncio.sleep(1)
        if not self.reaches:
            return {"it": said, "saw": watch.found}
        written = await asyncio.to_thread(self.user.written)
        arrived = written.replace(" ", "").lower() == self.sent
        letters = f"{len(self.sent)} of {len(self.sent)}" if arrived else written
        return {"it": said, "saw": watch.found, "letters that arrived": letters}

    # ── one browser ──────────────────────────────────────────────────

    async def browser(self, name: str, way: str, path: Path) -> None:
        creature, app = Creature(self.work / name, One(name, path)), INSTALLED.get(name)
        called = f"{name}, {way}"

        async def hidden() -> dict:
            await self.picture("before")
            found = await self.watched(lambda: creature.works(self.site))
            signs_in = f"{self.site.address}/signs-in"
            await creature.session.navigate(signs_in)
            found["apps now"] = [str(one) for one in apps() if self.is_ours(one.pid)]
            found["command"] = self.command()
            return found

        async def opens_their_own() -> dict:
            """Their icon is clicked while the creature's browser runs."""
            await asyncio.to_thread(self.user.opens, app)
            shown, took = await until(lambda: self.user.windows_of(app), WINDOW_S)
            found = {"their windows": shown, "after s": took, "front": front()}
            assert shown, found
            return found

        async def follows_link() -> dict:
            return await self.link(app)

        async def both() -> dict:
            """The creature works while the user's own browser is open."""
            found = await self.watched(lambda: creature.works(self.site))
            return found | {"their windows": self.user.windows_of(app)}

        async def quits() -> dict:
            """The user quits theirs; the creature's has to stay."""
            asked = await asyncio.to_thread(self.user.quits, app)
            left, _ = await until(lambda: not self.user.windows_of(app), 8)
            text = (await creature.session.navigate(f"{self.site.address}/after")).text
            found = {
                "they quit": left,
                "asked": asked,
                "creature lost its browser": "state was lost" in text,
            }
            assert left and not found["creature lost its browser"], found
            return found

        async def after_theirs() -> dict:
            """Theirs is there first; then the creature's starts, and a link is followed."""
            await creature.ends()
            await asyncio.to_thread(self.user.end, app)
            await asyncio.to_thread(self.user.opens, app)
            await until(lambda: self.user.windows_of(app), WINDOW_S)
            found = await self.watched(lambda: creature.works(self.site))
            return found | {"link": await self.link(app)}

        try:
            if await self.check(f"{called}: the creature browses", hidden) is None:
                return
            if app is not None:
                await self.check(f"{called}: the user opens their own", opens_their_own)
                await self.check(f"{called}: the user follows a link", follows_link)
                await self.check(f"{called}: both work", both)
                await self.check(f"{called}: the user quits theirs", quits)
                await self.check(f"{called}: theirs was there first", after_theirs)
        finally:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(creature.ends(), 60)
            if app is not None:
                await asyncio.to_thread(self.user.end, app)
            self.report.facts.setdefault("asked", []).extend(answer_all())

    async def link(self, app: Path) -> dict:
        path = f"/from-mail-{len(self.site.asked)}"
        await asyncio.to_thread(self.user.opens, app, self.site.address + path)

        def came() -> list[str]:
            return [browser for asked, browser in self.site.asked if asked == path]

        browsers, took = await until(came, LINK_S)
        shown = self.user.windows_of(app)
        found = {"came from": browsers, "after s": took, "their windows": shown}
        assert browsers and shown and "Headless" not in browsers[0], found
        return found

    @staticmethod
    def is_ours(process: int) -> bool:
        return process in {one.pid for one in psutil.Process().children(recursive=True)}

    @staticmethod
    def command() -> list[str]:
        """How the creature's browser was started."""
        for one in psutil.Process().children(recursive=True):
            with contextlib.suppress(psutil.Error):
                words = one.cmdline()
                if any(word.startswith("--headless") for word in words):
                    if not any(word.startswith("--type=") for word in words):
                        return words
        return []

    # ── with windows ─────────────────────────────────────────────────

    async def beside_a_window(self, name: str, path: Path) -> None:
        """The computer tools show a window of the browser; the browser tools work on."""
        creature = Creature(self.work / name, One(name, path))

        def ours() -> list[tuple]:
            seen = [w for w in windows.on_screen() if self.is_ours(w.process)]
            return [(w.title, w.box) for w in seen if w.layer == 0 and w.box[2] > 300]

        async def works() -> dict:
            address = f"{self.site.address}/window"
            window = await creature.kept.open_window(address, (60, 60, 900, 600))
            await asyncio.sleep(2)
            before = ours()
            found = await self.watched(lambda: creature.works(self.site))
            found |= {"windows before": before, "windows after": ours()}
            found["dock"] = in_dock()
            await window.close()
            left, _ = await until(lambda: not ours(), 5)
            found["windows once it was closed"] = ours()
            assert len(before) == len(found["windows after"]) == 1 and left, found
            return found

        await self.check(f"{name}: a window is open as well", works)
        with contextlib.suppress(Exception):
            await asyncio.wait_for(creature.ends(), 60)

    async def signs_in(self, name: str, path: Path) -> None:
        """The user signs in in a window, and closes it with its red button."""
        kept = KeptBrowser(
            self.work / name / "browser-logins", PlaywrightDriver(), One(name, path)
        )

        def lies_there(process: int) -> list[tuple]:
            mine = [w for w in windows.everywhere() if w.process == process]
            spaces = windows.on_some_space(w.id for w in mine)
            return [
                (w.id, w.title, w.box, w.layer, w.seen, w.id in spaces) for w in mine
            ]

        async def closes() -> dict:
            port = _free_port()
            address = f"{self.site.address}/signs-in"
            words = (*kept_window._ARGS, f"--remote-debugging-port={port}")
            with mock.patch.object(kept_window, "_ARGS", words):
                window = await kept.sign_in(address)
            process = window.pid
            await asyncio.sleep(5)
            open_ones = lies_there(process)
            pressed = [
                button.press()
                for one in Element.of(process).children("AXWindows")
                if (button := one.child("AXCloseButton")) is not None
            ] or await asyncio.to_thread(_close_tabs, port)
            found = {"pressed": pressed, "windows": open_ones, "after closing": []}
            for _ in range(4):
                await asyncio.sleep(1.5)
                found["after closing"].append((kept.signing_in, lies_there(process)))
            found["front"] = front()
            assert not kept.signing_in, found
            return found

        await self.check(f"{name}: the window to sign in is closed", closes)
        with contextlib.suppress(Exception):
            await asyncio.wait_for(kept.close(), 30)

    # ── all of it ────────────────────────────────────────────────────

    async def run(self) -> int:
        await asyncio.to_thread(self.user.begin)
        there: dict[str, Path] = {}
        if path := PROGRAM.path_of(CHROMIUM):
            there[CHROMIUM] = path
        for name, app in INSTALLED.items():
            program = app / "Contents" / "MacOS" / app.stem
            if program.is_file():
                there[name] = program
        self.report.facts["programs"] = {
            name: (str(path), await asyncio.to_thread(_version, path))
            for name, path in there.items()
        }
        self.report.write()
        for name, path in there.items():
            await self.browser(name, "as it is", path)
        for name in there.keys() & INSTALLED.keys():
            for way, make in WAYS.items():
                folder = self.work / f"app-{name}-{way.replace(' ', '-')}"

                async def makes(make=make, name=name, folder=folder) -> str:
                    began = time.monotonic()
                    made = await asyncio.to_thread(make, INSTALLED[name], folder)
                    self.made = made
                    return f"{made} in {time.monotonic() - began:.1f} s"

                if await self.check(f"{name}, {way}: made", makes):
                    await self.browser(name, way, self.made)
                await asyncio.to_thread(_discard, folder)
        for name, path in there.items():
            await self.beside_a_window(name, path)
            await self.signs_in(name, path)
        await asyncio.to_thread(self.user.end, TEXTEDIT)
        return self.report.failed


def _version(program: Path) -> str:
    asked = [str(program), "--version"]
    done = subprocess.run(asked, capture_output=True, text=True, timeout=60)
    return done.stdout.strip()


def _free_port() -> int:
    with socket.create_server(("127.0.0.1", 0)) as server:
        return server.getsockname()[1]


def _close_tabs(port: int) -> list[str]:
    """Close every tab, as nothing may press the red button of the window here."""
    address = f"http://127.0.0.1:{port}/json"
    with urllib.request.urlopen(f"{address}/list", timeout=10) as answer:
        tabs = [one["id"] for one in json.load(answer) if one["type"] == "page"]
    for tab in tabs:
        urllib.request.urlopen(f"{address}/close/{tab}", timeout=10).close()
    return tabs


def _discard(folder: Path) -> None:
    subprocess.run(["/bin/rm", "-rf", str(folder)], timeout=120)


def main() -> None:
    words = argparse.ArgumentParser(description=__doc__)
    words.add_argument("--out", type=Path, required=True)
    words.add_argument("--here", action="store_true", help="on a Mac of a person")
    words.add_argument("--apps", type=Path, help="where Chrome is, if not all users'")
    said = words.parse_args()
    if not said.here:
        only_on_a_runner()
    elif running := [
        name for name in (TEXTEDIT, *INSTALLED.values()) if User.theirs(name)
    ]:
        sys.exit(f"Quit these first, as the trial ends them: {running}")
    if said.apps:
        INSTALLED["chrome"] = said.apps / INSTALLED["chrome"].name
    sys.exit(asyncio.run(Trial(said.out.resolve()).run()))


if __name__ == "__main__":
    main()
