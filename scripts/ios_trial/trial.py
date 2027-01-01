"""KT on an iPhone or iPad in the simulator, before and after the repair of its top edge.

    trial.py --before TREE --after TREE --device NAME --ios VERSION --xctestrun FILE --out FOLDER

Each tree has its page built. The page is looked at in Safari and from the home screen: the
first page, a conversation, the settings, in the dark and the light theme, and with a bar at
the top. Beside the whole pictures lie `sheet-*.png`, where the top and the lower edge of both
stand side by side, and `report.json` with what the page says of itself and how sharp the
line below the clock is.
"""

import argparse
import json
import os
import plistlib
import shutil
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from PIL import Image, ImageChops, ImageDraw, ImageStat

HERE = Path(__file__).parent
PORTS = {"before": 8101, "after": 8102}
STATE = """(() => {
  const probe = document.body.appendChild(document.createElement("div"))
  probe.style.cssText = "position:absolute;visibility:hidden;padding:env(safe-area-inset-top) 0 env(safe-area-inset-bottom)"
  const { paddingTop, paddingBottom } = getComputedStyle(probe)
  probe.remove()
  const edge = document.querySelector(".kt-top-edge")
  return {
    path: location.pathname + location.search,
    standalone: navigator.standalone, width: innerWidth, height: innerHeight,
    top: paddingTop, bottom: paddingBottom, dark: document.documentElement.className,
    asked: matchMedia("(prefers-color-scheme: dark)").matches, seen: document.visibilityState,
    edge: edge && getComputedStyle(edge).backgroundColor,
    agent: navigator.userAgent,
  }
})()"""
SCROLL = """(() => {
  const all = [...document.querySelectorAll("*")].filter((one) =>
    one.checkVisibility() && one.scrollHeight > one.clientHeight + 40 && one.clientHeight > 200
    && /auto|scroll/.test(getComputedStyle(one).overflowY))
  for (const one of all) one.scrollTop = 160
  return all.length
})()"""
IN_PLACE = """(() => { const edge = document.querySelector(".kt-top-edge")
  if (edge) edge.style.backgroundColor = "rgb(200, 40, 40)"; return !!edge })()"""
GONE = """(() => { document.querySelector(".kt-top-edge")?.remove(); return true })()"""
ANEW = """(() => { const edge = document.querySelector(".kt-top-edge")
  if (edge) edge.replaceWith(edge.cloneNode()); return !!edge })()"""


class Pages:
    """What the pages are asked, and what they answer."""

    def __init__(self) -> None:
        self.asked: dict[str, tuple[int, str]] = {}
        self.answers: dict[int, object] = {}
        self.seen: dict[str, float] = {}
        self.count = 0
        pages = self

        class Handler(BaseHTTPRequestHandler):
            def _say(self, value: object) -> None:
                body = json.dumps(value).encode()
                self.send_response(200)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                who = parse_qs(urlsplit(self.path).query)["who"][0]
                pages.seen[who] = time.monotonic()
                number, js = pages.asked.pop(who, (0, ""))
                self._say({"n": number, "js": js})

            def do_POST(self) -> None:
                number = int(parse_qs(urlsplit(self.path).query)["n"][0])
                body = self.rfile.read(int(self.headers["Content-Length"]))
                pages.answers[number] = json.loads(body)
                self._say(True)

            def log_message(self, *args: object) -> None:
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 8200), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()

    def here(self, who: str, timeout: float) -> bool:
        """Whether the page `who` asks within `timeout` seconds from now on."""
        since = time.monotonic()
        while time.monotonic() < since + timeout:
            if self.seen.get(who, 0) > since:
                return True
            time.sleep(0.2)
        return False

    def ask(self, who: str, js: str, timeout: float = 30) -> object:
        self.count += 1
        number = self.count
        self.asked[who] = (number, js)
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if number in self.answers:
                return self.answers.pop(number)
            time.sleep(0.1)
        self.asked.pop(who, None)
        return {"error": "no answer"}


def run(*argv: str, timeout: float = 300, check: bool = True) -> str:
    done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    if check and done.returncode:
        raise RuntimeError(f"{argv}: {done.stdout[-1500:]}{done.stderr[-1500:]}")
    return done.stdout


def simctl(*argv: str, **how: object) -> str:
    return run("xcrun", "simctl", *argv, **how)


class Phone:
    def __init__(self, name: str, ios: str, out: Path, xctestrun: str) -> None:
        self.out, self.xctestrun = out, xctestrun
        runtimes = json.loads(simctl("list", "runtimes", "-j"))["runtimes"]
        runtime = next(
            one
            for one in runtimes
            if one["platform"] == "iOS"
            and one["version"].startswith(ios)
            and any(name == kind["name"] for kind in one["supportedDeviceTypes"])
        )
        kind = next(
            one for one in runtime["supportedDeviceTypes"] if one["name"] == name
        )
        self.version = f"{runtime['version']} ({runtime['buildversion']})"
        self.id = simctl(
            "create", "trial", kind["identifier"], runtime["identifier"]
        ).strip()
        simctl("boot", self.id)
        simctl("bootstatus", self.id, "-b", timeout=900)
        simctl("status_bar", self.id, "override", "--time", "9:41", check=False)
        self.appearance("dark")

    def appearance(self, theme: str) -> None:
        simctl("ui", self.id, "appearance", theme)

    def open(self, url: str) -> None:
        for _ in range(4):
            try:
                simctl("openurl", self.id, url, timeout=120)
                return
            except (RuntimeError, subprocess.TimeoutExpired) as error:
                print("openurl:", str(error)[-200:], flush=True)
                time.sleep(10)

    def picture(self, path: Path) -> None:
        simctl("io", self.id, "screenshot", str(path))

    def hand(self, test: str, folder: Path) -> bool:
        """Let the finger do `test`; whether it says that it could."""
        folder.mkdir(parents=True, exist_ok=True)
        argv = ["xcodebuild", "test-without-building", "-xctestrun", self.xctestrun]
        argv += ["-destination", f"id={self.id}", f"-only-testing:Hand/Hand/{test}"]
        argv += ["-resultBundlePath", str(folder / f"{test}.xcresult")]
        env = os.environ | {"TEST_RUNNER_OUT": str(folder)}
        with open(folder / f"{test}.log", "w", encoding="utf-8") as log:
            try:
                done = subprocess.run(
                    argv, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=900
                )
            except subprocess.TimeoutExpired:
                return False
        return not done.returncode

    def put_clip(self, url: str, icon: Path) -> None:
        """Lay the page on the home screen without a finger, as the system keeps it."""
        home = Path.home() / "Library/Developer/CoreSimulator/Devices" / self.id
        clip = home / f"data/Library/WebClips/{str(uuid.uuid4()).upper()}.webclip"
        clip.mkdir(parents=True)
        shutil.copy(icon, clip / "icon.png")
        said = {
            "Title": "KT",
            "URL": url,
            "FullScreen": True,
            "StatusBarStyle": "UIStatusBarStyleDefault",
            "ApplicationBundleIdentifier": "com.apple.webapp",
            "RemovalDisallowed": False,
        }
        (clip / "Info.plist").write_bytes(plistlib.dumps(said))
        argv = ("spawn", self.id, "launchctl", "stop", "com.apple.SpringBoard")
        simctl(*argv, check=False)
        time.sleep(25)

    def end(self) -> None:
        simctl("shutdown", self.id, check=False)
        simctl("delete", self.id, check=False)


def start(tree: Path, name: str, out: Path) -> tuple[subprocess.Popen, Path, str]:
    """KT of `tree`; its process, its folder and the id of a conversation."""
    folder = out / "kt" / name
    folder.mkdir(parents=True)
    index = tree / "src/kohakuterrarium/web_dist/index.html"
    shutil.copy(HERE / "page.js", index.parent / "trial-page.js")
    text = index.read_text(encoding="utf-8")
    if "trial-page" not in text:
        script = '<script src="/trial-page.js"></script></body>'
        index.write_text(text.replace("</body>", script), encoding="utf-8")
    path = os.pathsep.join((str(tree / "src"), str(tree)))
    argv = [sys.executable, str(HERE / "serve.py"), str(PORTS[name]), str(folder)]
    env = os.environ | {"PYTHONPATH": path}
    log = open(folder / "serve.log", "w", encoding="utf-8")
    process = subprocess.Popen(
        argv, env=env, cwd=folder, stdout=log, stderr=subprocess.STDOUT
    )
    for _ in range(240):
        if (folder / "session").exists():
            return process, folder, (folder / "session").read_text()
        if process.poll() is not None:
            break
        time.sleep(0.5)
    raise RuntimeError((folder / "serve.log").read_text()[-3000:])


def sharpness(path: Path, points: float) -> dict:
    """How much neighbouring points differ in the line below the clock, and two colours."""
    picture = Image.open(path).convert("RGB")
    scale = picture.width / points
    band = picture.crop((0, int(62 * scale), picture.width, int(110 * scale)))
    gray = band.convert("L")
    moved = ImageChops.offset(gray, 1, 0)
    step = ImageChops.difference(gray, moved).crop((2, 0, gray.width - 2, gray.height))
    edge = int(3 * scale)
    return {
        "largest step": step.getextrema()[1],
        "mean step": round(ImageStat.Stat(step).mean[0], 3),
        "at the clock": picture.getpixel((edge, int(20 * scale))),
        "below it": picture.getpixel((edge, int(80 * scale))),
    }


def look(phone, pages, name, where, session, stop, report) -> None:
    """Every view of the page `name` in `where`, each with a picture."""
    who = f"{PORTS[name]}-{where}"

    def go(path: str) -> None:
        js = f"setTimeout(() => location.assign({json.dumps(path)}), 50), true"
        pages.ask(who, js)
        time.sleep(1)
        pages.here(who, 30)
        time.sleep(4)

    def keep(view: str) -> None:
        path = phone.out / f"{where}-{view}-{name}.png"
        phone.picture(path)
        state = pages.ask(who, STATE)
        width = state.get("width") if isinstance(state, dict) else None
        found = sharpness(path, width) if width else {}
        report[f"{where} {view} {name}"] = {"page": state, **found}
        print(where, view, name, found, state, flush=True)

    def theme(name_of: str, chosen: str) -> None:
        """Let the system change its theme, and tell how long the page takes to follow."""
        phone.appearance(chosen)
        since, took = time.monotonic(), None
        while took is None and time.monotonic() < since + 20:
            state = pages.ask(who, STATE)
            if isinstance(state, dict) and state.get("asked") == (chosen == "dark"):
                took = round(time.monotonic() - since, 1)
            time.sleep(0.5)
        time.sleep(3)
        report[f"{where} {name_of} {name} followed after"] = took
        keep(name_of)

    time.sleep(5)
    keep("first")
    theme("first-light", "light")
    theme("first-dark-again", "dark")
    pages.ask(who, IN_PLACE)
    time.sleep(2)
    keep("red-in-place")
    pages.ask(who, ANEW)
    time.sleep(2)
    keep("red-anew")
    # The same page without the element, for what the system does by itself.
    go("/")
    pages.ask(who, GONE)
    time.sleep(2)
    keep("taken-away")
    theme("taken-away-light", "light")
    theme("taken-away-dark-again", "dark")
    go(f"/?open=session/{session}")
    keep("session")
    pages.ask(who, SCROLL)
    time.sleep(2)
    keep("session-scrolled")
    go("/?open=settings")
    keep("settings")
    pages.ask(who, SCROLL)
    time.sleep(2)
    keep("settings-scrolled")
    go("/")
    if stop:
        stop()
        time.sleep(25)
        keep("bar")


def sheets(out: Path) -> None:
    """Before and after side by side: the top, and the lower edge."""
    for before in sorted(out.glob("*-before.png")):
        after = before.with_name(before.name.replace("-before", "-after"))
        if not after.exists():
            continue
        both = [Image.open(one).convert("RGB") for one in (before, after)]
        width, height = both[0].size
        top, low = int(height * 0.28), int(height * 0.12)
        sheet = Image.new("RGB", (width * 2 + 40, top + low + 100), "white")
        pen = ImageDraw.Draw(sheet)
        for n, picture in enumerate(both):
            x = n * (width + 40)
            pen.text((x + 20, 10), ("before", "after")[n], fill="black", font_size=40)
            sheet.paste(picture.crop((0, 0, width, top)), (x, 70))
            sheet.paste(picture.crop((0, height - low, width, height)), (x, top + 90))
        sheet.thumbnail((1400, 1400))
        sheet.save(out / f"sheet-{before.name.replace('-before', '')}")


def main() -> None:
    ask = argparse.ArgumentParser()
    for name in ("before", "after", "device", "ios", "xctestrun", "out"):
        ask.add_argument(f"--{name}", required=True)
    said = ask.parse_args()
    out = Path(said.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    pages, report = Pages(), {}
    failed = False
    for name in PORTS:
        tree = Path(getattr(said, name)).resolve()
        phone = process = None
        try:
            process, folder, session = start(tree, name, out)
            phone = Phone(said.device, said.ios, out, said.xctestrun)
            report["system"] = phone.version
            url = f"http://127.0.0.1:{PORTS[name]}/"
            phone.open(url)
            report[f"safari opened {name}"] = pages.here(f"{PORTS[name]}-safari", 120)
            hands = out / f"hand-{name}"
            added = phone.hand("testAdd", hands / "add")
            if not added:
                phone.open(url)
                added = phone.hand("testAdd", hands / "add-again")
            at_home = f"{PORTS[name]}-home"
            opened = phone.hand("testOpen", hands / "open")
            opened = pages.here(at_home, 20) and opened
            report[f"by the finger {name}"] = {"added": added, "opened": opened}
            if not pages.here(at_home, 5):
                icon = tree / "src/kohakuterrarium/web_dist/favicon-tile-180.png"
                phone.put_clip(url, icon)
                phone.hand("testOpen", hands / "open-clip")
                report[f"as a clip {name}"] = pages.here(at_home, 20)
            stop = (folder / "stop").touch
            if pages.here(at_home, 5):
                look(phone, pages, name, "home", session, None, report)
            else:
                failed = True
            phone.open(url)
            if pages.here(f"{PORTS[name]}-safari", 60):
                look(phone, pages, name, "safari", session, stop, report)
            else:
                failed = True
            # From the home screen once more, now with the bar of a KT that is silent.
            phone.hand("testOpen", hands / "open-bar")
            if pages.here(at_home, 20):
                time.sleep(20)
                path = out / f"home-bar-{name}.png"
                phone.picture(path)
                state = pages.ask(at_home, STATE)
                report[f"home bar {name}"] = {"page": state}
        except Exception as error:
            failed = True
            report[f"fault {name}"] = repr(error)
            print(repr(error), flush=True)
        finally:
            (out / "report.json").write_text(json.dumps(report, indent=1))
            if phone:
                phone.end()
            if process:
                (out / "kt" / name / "stop").touch()
                try:
                    process.wait(60)
                except subprocess.TimeoutExpired:
                    process.kill()
    sheets(out)
    shutil.rmtree(out / "kt", ignore_errors=True)
    print(json.dumps(report, indent=1))
    sys.exit(failed)


if __name__ == "__main__":
    main()
