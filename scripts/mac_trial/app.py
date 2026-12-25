"""Install the app from its ``.dmg``, update it, start it as a login does, and remove it."""

import _socket
import argparse
import asyncio
import functools
import http.server
import json
import os
import plistlib
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

from local_server import LocalServer
from report import Report, only_on_a_runner, photograph

# Where the app goes: a Mac of our own has the app of its owner in /Applications.
APPS = Path(os.environ.get("KT_TRIAL_APPS", "/Applications"))
APP = APPS / "KohakuTerrarium.app"
RESOURCES = APP / "Contents" / "Resources"
AGENTS = Path.home() / "Library" / "LaunchAgents"
REPOSITORY = Path(__file__).parents[2]
SMOKE = REPOSITORY / "packaging" / "desktop" / "installed_smoke.py"
FEED_PORT, SERVER_PORT = 8765, 8019
# What a browser writes on what it downloaded, so that macOS looks at it.
DOWNLOADED = "0081;00000000;Safari;"


def said(*command: object, check: bool = True, **more) -> str:
    done = subprocess.run(
        [str(part) for part in command],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        **more,
    )
    if check and done.returncode:
        raise RuntimeError(f"{command} ended with {done.returncode}:\n{done.stdout}")
    return done.stdout.strip()


def _in_use(release: Path) -> tuple[str, float]:
    """What KT says of a release, and how long it takes; in a process of its own, as this
    one has nothing of KT."""
    code = "import sys, pathlib; from kohakuterrarium.launcher.keeping import in_use; "
    code += "print(in_use(pathlib.Path(sys.argv[1])))"
    environment = {**os.environ, "PYTHONPATH": str(REPOSITORY / "src")}
    began = time.monotonic()
    told = said(sys.executable, "-c", code, release, env=environment)
    return told, round(time.monotonic() - began, 2)


def program() -> Path:
    return next(path for path in (APP / "Contents" / "MacOS").iterdir())


def version() -> str:
    about = plistlib.loads((APP / "Contents" / "Info.plist").read_bytes())
    return about["CFBundleShortVersionString"]


class Trial:
    def __init__(self, out: Path, old: Path, new: Path, versions: list[str]) -> None:
        self.report = Report(out / "app")
        self.old, self.new = old, new
        self.first, self.second = versions
        self.config = out / "app-config"
        self.config.mkdir(parents=True, exist_ok=True)
        self.environment = {**os.environ, "KT_CONFIG_DIR": str(self.config)}

    async def check(self, name: str, does) -> None:
        await self.report.check(name, does, self.picture, 1200.0)

    async def picture(self, name: str) -> None:
        await asyncio.to_thread(photograph, self.report.folder / f"{name}.png")

    def kt(self, *words: str, check: bool = True) -> str:
        """``kt`` as the terminal command of the app runs it."""
        environment = {
            **self.environment,
            "PYTHONPATH": str(RESOURCES / "bootstrap"),
            "KT_BOOTSTRAP_DIR": str(RESOURCES / "bootstrap"),
            "KT_PYTHON": str(RESOURCES / "python" / "bin" / "python3"),
        }
        launcher = "kohakuterrarium.launcher"
        python = environment["KT_PYTHON"]
        return said(python, "-m", launcher, *words, check=check, env=environment)

    async def install_from_the_dmg(self):
        volume = self.report.folder / "volume"
        volume.mkdir(exist_ok=True)
        APPS.mkdir(parents=True, exist_ok=True)
        said("xattr", "-w", "com.apple.quarantine", DOWNLOADED, self.old)
        said("hdiutil", "attach", self.old, "-mountpoint", volume, "-nobrowse")
        listed = said("ls", "-la", volume)
        said("ditto", f"{volume}/{APP.name}", APP)
        said("hdiutil", "detach", volume)
        volume.rmdir()
        assert version() == self.first, version()
        return listed

    async def what_macos_says_of_it(self):
        """An app without a signature of Apple's is stopped at its first start."""
        return {
            "signature": said("codesign", "-dvv", "-r-", APP, check=False),
            "whole": said("codesign", "--verify", "--deep", "--strict", APP),
            "gatekeeper": said("spctl", "-a", "-vv", APP, check=False),
            "marked": said("xattr", "-l", APP, check=False),
        }

    async def allowed_by_hand(self):
        """What "Open Anyway" in System Settings comes to."""
        said("xattr", "-dr", "com.apple.quarantine", APP)
        return said("xattr", "-l", APP, check=False)

    async def runs(self):
        return await asyncio.to_thread(
            said,
            *(sys.executable, SMOKE, "--exe", program(), "--resources", RESOURCES),
            *("--config-dir", self.config),
        )

    async def updates_itself(self):
        serve = functools.partial(
            http.server.SimpleHTTPRequestHandler, directory=str(self.new)
        )
        feed = LocalServer(FEED_PORT, serve)
        threading.Thread(target=feed.serve_forever, daemon=True).start()
        before = said("codesign", "-dvv", "-r-", APP)
        out = self.report.folder / "update.json"
        environment = {
            **self.environment,
            "KT_DESKTOP_SMOKE_OUT": str(out),
            "KT_DESKTOP_SMOKE_UPDATE": "install",
        }
        started = subprocess.Popen([str(program())], env=environment)
        told, until = {}, time.monotonic() + 900
        while time.monotonic() < until:
            await asyncio.sleep(2)
            try:
                told = json.loads(out.read_text(encoding="utf-8"))
            except (FileNotFoundError, ValueError):
                continue
            if (told.get("shellUpdate") or {}).get("upToDate"):
                break
        feed.shutdown()
        now = version()
        assert now == self.second, (now, told, started.poll())
        return {
            "report": told,
            "before": before,
            "after": said("codesign", "-dvv", "-r-", APP),
        }

    async def the_new_release_runs(self):
        active = (self.config / "runtime" / "active").read_text(encoding="utf-8")
        ran = await self.runs()
        spoken = self.kt("--version")
        assert self.second in spoken, (active, spoken)
        return active, spoken, ran

    async def knows_a_release_in_use(self):
        """What keeps an older release from being deleted while a program runs from it."""
        release = self.config / "in-use"
        release.mkdir()
        library = shutil.copy2(_socket.__file__, release)
        code = f"import ctypes; ctypes.CDLL({library!r}); print(1, flush=True); input()"
        before, took = _in_use(release)
        runs = subprocess.Popen(
            [sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE
        )
        runs.stdout.readline()
        while_it_runs, _ = _in_use(release)
        runs.communicate(b"\n")
        after, _ = _in_use(release)
        shutil.rmtree(release)
        told = before, while_it_runs, after
        assert told == ("False", "True", "False"), told
        return {"seconds of one question": took}

    async def app_starts_at_login(self):
        """The entry the switch in the settings writes, started as a login starts it."""
        entry = AGENTS / f"{APP.stem}.plist"
        order = {
            "Label": APP.stem,
            "ProgramArguments": [str(program()), "--background"],
            "RunAtLoad": True,
            "EnvironmentVariables": {"KT_CONFIG_DIR": str(self.config)},
        }
        AGENTS.mkdir(parents=True, exist_ok=True)
        entry.write_bytes(plistlib.dumps(order))
        me = f"gui/{os.getuid()}"
        said("launchctl", "bootstrap", me, entry)
        await asyncio.sleep(40)
        running = said("pgrep", "-fl", str(program()), check=False)
        state = said("launchctl", "print", f"{me}/{APP.stem}", check=False)
        await self.picture("started-by-the-login")
        said("launchctl", "bootout", f"{me}/{APP.stem}", check=False)
        entry.unlink()
        assert "--background" in running, (running, state)
        return running, state[:1500]

    async def server_starts_at_login(self):
        before = set(AGENTS.glob("*.plist"))
        self.kt("serve", "at-login", "on", "--port", str(SERVER_PORT))
        (entry,) = set(AGENTS.glob("*.plist")) - before
        order = plistlib.loads(entry.read_bytes())
        me = f"gui/{os.getuid()}"
        said("launchctl", "bootstrap", me, entry)
        answer, until = "", time.monotonic() + 90
        while not answer and time.monotonic() < until:
            await asyncio.sleep(1)
            try:
                address = f"http://127.0.0.1:{SERVER_PORT}/healthz"
                with urllib.request.urlopen(address, timeout=5) as page:
                    answer = page.read().decode()
            except OSError:
                continue
        state = said("launchctl", "print", f"{me}/{entry.stem}", check=False)
        assert answer, (order, state)
        status = self.kt("serve", "status", check=False)
        self.kt("serve", "stop", check=False)
        said("launchctl", "bootout", f"{me}/{entry.stem}", check=False)
        off = self.kt("serve", "at-login", "off")
        assert set(AGENTS.glob("*.plist")) == before, list(AGENTS.iterdir())
        return order, answer, status, off, sorted(before)

    async def is_removed(self):
        """What stays after the command, and after the app went to the Trash."""
        told = self.kt("self-uninstall", "--yes", check=False)
        shutil.rmtree(APP)
        library = Path.home() / "Library"
        left = [
            str(path)
            for folder in (library, *library.iterdir())
            if folder.is_dir() and os.access(folder, os.R_OK)
            for path in folder.glob("*ohaku*")
        ]
        kept = [str(path) for path in self.config.rglob("*") if path.is_file()][:60]
        assert not (self.config / "runtime" / "versions").exists(), (told, kept)
        return {"told": told, "in Library": left, "in the folder of KT": kept}

    async def run(self) -> int:
        for does in (
            *(self.install_from_the_dmg, self.what_macos_says_of_it),
            *(self.allowed_by_hand, self.runs, self.updates_itself),
            *(self.the_new_release_runs, self.knows_a_release_in_use),
            *(self.app_starts_at_login, self.server_starts_at_login),
            self.is_removed,
        ):
            await self.check(does.__name__.replace("_", " "), does)
        return self.report.failed


def main() -> None:
    only_on_a_runner()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--old", type=Path, required=True, help="the first .dmg")
    parser.add_argument("--new", type=Path, required=True, help="the served folder")
    parser.add_argument("--versions", nargs=2, required=True)
    asked = parser.parse_args()
    trial = Trial(
        asked.out.resolve(), asked.old.resolve(), asked.new.resolve(), asked.versions
    )
    sys.exit(1 if asyncio.run(trial.run()) else 0)


if __name__ == "__main__":
    main()
