"""Let a creature's hand work beside a user on this Mac, and keep pictures of it."""

import argparse
import asyncio
import io
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
import wave
from array import array
from pathlib import Path

from page import Page
from parts import at as parts_at
from parts import of_program
from questions import answer_all
from report import Report, only_on_a_runner, photograph

from kohakuterrarium.computer.errors import (
    ScreenError,
    UserWorksHereError,
)
from kohakuterrarium.computer.macos.hand.system import processes
from kohakuterrarium.computer.macos.hand.system.api import MacApi
from kohakuterrarium.computer.macos.place import MacPlace
from kohakuterrarium.computer.places.protocol import READY, Desk

HERE = Path(__file__).parent
CHINESE = "琥珀生態瓶 Grüße 你好，世界"
TEXTEDIT, TERMINAL = "TextEdit", "Terminal.app"
# What macOS calls them in English and in Traditional Chinese.
SAVE, UNNAMED = ("Save", "儲存"), ("Untitled", "未命名")
RATE = 48_000
WAYS = math.sin, math.cos
# From the top of a window of TextEdit to the middle of its first line.
FIRST_LINE = 34


class Front(threading.Thread):
    """Writes down each change of the program in front."""

    def __init__(self, api: MacApi) -> None:
        super().__init__(daemon=True)
        self._api = api
        self.changes: list[tuple[float, str]] = []

    def run(self) -> None:
        last = None
        while True:
            now = self._api.front()
            if now != last:
                name = Path(self._api.path(now)).name
                self.changes.append((round(time.monotonic(), 2), f"{now} {name}"))
                last = now
            time.sleep(0.02)


class Trial:
    def __init__(self, out: Path) -> None:
        self.report = Report(out / "screen")
        self.folder = out / "work"
        self.folder.mkdir(parents=True, exist_ok=True)
        self.api = MacApi()
        self.place = MacPlace(out / "place")
        self.desk = Desk("trial", "creature", self.folder)
        self.front = Front(self.api)
        self.screen = None
        self.log = self.folder / "small.log"
        self.page = Page(out / "screen" / "page.txt")
        self.reads_words = False

    async def check(self, name: str, does) -> None:
        await self.report.check(name, does, self.pictures)
        self.report.facts["front"] = self.front.changes

    async def pictures(self, name: str) -> None:
        folder = self.report.folder
        await asyncio.to_thread(photograph, folder / f"{name}-monitor.png")
        if self.screen is not None and self.screen.alive:
            shown = await asyncio.wait_for(self.screen.picture(), 60)
            (folder / f"{name}-desk.png").write_bytes(shown)

    async def do(self, kind: str, **values):
        said = await self.screen.perform({"do": kind, **values})
        await asyncio.sleep(0.4)
        return said

    async def person(self, *words: str) -> str:
        """What the person does, in a process of its own."""
        child = await asyncio.create_subprocess_exec(
            *(sys.executable, HERE / "person.py", *words),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        return (await child.communicate())[0].decode().strip()

    async def refused(self, kind: str, **values) -> str:
        """Why a step that cannot be done is not; it names nothing of the driver's own."""
        try:
            await self.do(kind, **values)
        except ScreenError as exc:
            assert "delivery_mode" not in str(exc), exc
            return str(exc)
        raise AssertionError(f"{kind} {values} was done")

    async def until(self, there, seconds: float = 15.0):
        """What ``there`` gives once it gives something."""
        end = time.monotonic() + seconds
        while not (found := there()) and time.monotonic() < end:
            await asyncio.sleep(0.2)
        return found

    async def window(self, title: str):
        for window in await self.screen.windows():
            if title in window.title:
                return window
        raise AssertionError(f"no window {title!r} in {await self.screen.windows()}")

    async def center(self, title: str) -> dict[str, int]:
        window = await self.window(title)
        return {
            "x": window.x + window.width // 2,
            "y": window.y + window.height // 2,
        }

    def events(self) -> list[dict]:
        if not self.log.exists():
            return []
        lines = self.log.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines]

    async def system(self):
        """What the functions of macOS say, for each kind of window that is there."""
        api = self.api
        front = api.front()
        return {
            "macos": platform.mac_ver()[0],
            "machine": platform.machine(),
            "asker": processes.asker(),
            "area": api.work_area(),
            "front": (front, api.path(front), api.main_window(front)),
            "windows": [(w, api.kind(w)) for w in api.windows()],
            "elsewhere": api.elsewhere(),
            "began": api.began(os.getpid()),
            "session": api.session(front),
            "worked": api.worked_s(os.getpid()),
            "lineage": api.lineage(os.getpid()),
            "asked": answer_all(),
            "editor": api.default_app(str(self.folder / "x.txt")),
            "browser": api.default_app("https://example.com"),
            "untouched": api.untouched_s(),
        }

    async def set_up(self):
        said = []
        before = await self.place.state()
        await self.place.set_up(said.append)
        state = await self.place.state()
        assert state.status == READY, (before, state, await self.place.controls())
        self.reads_words = self.place.features.words
        return {"before": before, "after": state, "stages": said[-1:]}

    async def user_begins(self):
        """The user has a letter open in TextEdit, in front."""
        letter = self.folder / "letter.txt"
        letter.write_text("Dear bank,\n", encoding="utf-8")
        subprocess.run(["/usr/bin/open", "-a", TEXTEDIT, letter], check=True)
        await asyncio.sleep(5)
        theirs = [w.process for w in self.api.windows() if "letter" in w.title]
        assert theirs, self.api.windows()
        self.users = theirs[0]
        front = self.api.path(self.api.front())
        assert TEXTEDIT in front, front

    async def open_desk(self):
        self.screen = await self.place.open(self.desk)
        others = await self.screen.others()
        assert any("letter" in title for title in others), others
        assert await self.screen.windows() == []
        return {"size": self.screen.size, "others": others}

    async def opens_beside(self):
        note = self.folder / "note.txt"
        note.write_text("first line\nsecond line\nthird line\n", encoding="utf-8")
        said = await self.do("open", text="note.txt")
        windows = await self.screen.windows()
        assert [w.title for w in windows if "note" in w.title], (said, windows)
        assert not [w for w in windows if "letter" in w.title], windows
        assert self.api.front() == self.users, self.front.changes
        return said, windows

    async def _note_is(self, expected: str):
        await self.do("key", keys="cmd+s")
        await asyncio.sleep(1)
        text = (self.folder / "note.txt").read_text(encoding="utf-8")
        assert text == expected, text

    async def types(self):
        await self.do("click", **await self.center("note"))
        await self.do("key", keys="cmd+a")
        said = await self.do("type", text=f"hello\n{CHINESE}\n")
        await self._note_is(f"hello\n{CHINESE}\n")
        return said

    async def chooses_from_the_menu(self):
        await self.do("menu", text="Edit > Select All")
        said = await self.do("type", text="replaced")
        await self._note_is("replaced")
        return said

    async def keys_and_a_drag(self):
        await self.do("key", keys="cmd+a")
        await self.do("type", text="one two three")
        await self.do("key", keys="shift+left", count=5)
        await self.do("type", text="four")
        await self._note_is("one two four")
        window = await self.window("note")
        line = window.y + FIRST_LINE
        path = [[window.x + 6, line], [window.x + window.width - 60, line]]
        await self.do("drag", path=path)
        await self.do("type", text="dragged")
        await self._note_is("dragged")

    async def text_right_after_keys(self):
        """Text goes another way than keys, and may not overtake them."""
        expected = ""
        for number in range(10):
            expected = f"{number} 琥珀"
            await self.screen.perform({"do": "key", "keys": "cmd+a"})
            await self.screen.perform({"do": "type", "text": expected})
        await self.screen.perform({"do": "key", "keys": "enter"})
        await self.screen.perform({"do": "type", "text": "end"})
        await self._note_is(f"{expected}\nend")

    async def long_text(self):
        text = "".join(f"{number} 琥珀 line\n" for number in range(400))
        await self.do("key", keys="cmd+a")
        began = time.monotonic()
        said = await self.do("type", text=text)
        await self._note_is(text)
        return said, round(time.monotonic() - began, 1)

    async def scrolls(self):
        before = await self.screen.picture()
        await self.do("scroll", dy=-20, **await self.center("note"))
        await asyncio.sleep(1)
        assert before != await self.screen.picture()

    async def reads(self):
        if not self.reads_words:
            try:
                return await self.words()
            except ScreenError as exc:
                assert "cannot be read on this computer" in str(exc), exc
                return str(exc)
        words = await self.words()
        assert any("line" in text for text in words), words
        return words[:12]

    async def words(self) -> list[str]:
        return [line.text for line in await self.screen.words()]

    async def pinyin_in_a_native_field(self):
        on = await self.person("--method", "com.apple.inputmethod.SCIM")
        await self.do("click", **await self.center("note"))
        await self.do("key", keys="cmd+a")
        said = await self.do("type", text=f"nihao {CHINESE}")
        await self._note_is(f"nihao {CHINESE}")
        after = await self.person("--method", "?")
        return on, said, after

    async def hears(self):
        """What a program of the creature plays, and not what one of the user plays."""
        command = ["/usr/sbin/system_profiler", "SPAudioDataType"]
        devices = subprocess.run(command, capture_output=True, text=True).stdout
        (self.report.folder / "sound-devices.txt").write_text(devices, encoding="utf-8")
        for name, tone in (("creature", 440), ("user", 1000)):
            _write_tone(self.folder / f"{name}.wav", tone)
        users = subprocess.Popen(["/usr/bin/afplay", self.folder / "user.wav"])
        try:
            code = f"afplay {self.folder / 'creature.wav'} >/dev/null 2>&1 &"
            await self.do("run", code=code, timeout=30)
            await asyncio.sleep(1)
            pieces, heard = await asyncio.wait_for(self._hear(), 120)
        except Exception as exc:
            raise AssertionError(f"{type(exc).__name__}: {exc}\n{devices}") from exc
        finally:
            users.kill()
        (self.report.folder / "heard.wav").write_bytes(heard.wav)
        with wave.open(io.BytesIO(heard.wav)) as file:
            sound = array("h", file.readframes(file.getnframes()))[::2]
        loud = {tone: _loudness(sound, tone) for tone in (440, 1000)}
        assert loud[440] > 1000 and loud[440] > 20 * loud[1000], (loud, devices)
        assert any(map(any, pieces)), ("nothing was heard live", devices)
        return {"seconds": heard.seconds, "loudness": loud, "devices": devices}

    async def _hear(self):
        """Some live pieces, and then a recording of two seconds."""
        live = await self.screen.hear()
        pieces = [await live.next() for _ in range(5)]
        await live.close()
        recording = await self.screen.listen(2)
        while left := await recording.left():
            await asyncio.sleep(left)
        return pieces, await recording.end()

    async def small_window(self):
        code = f"exec {sys.executable} {HERE / 'small_window.py'} {self.log} &\nsleep 6"
        said = await self.do("run", code=code, timeout=30)
        window = await self.window("Small window")
        assert self.api.front() == self.users, self.front.changes
        return said, window, self.events()

    async def tk_is_told_apart(self):
        """Tk asks the pointer of the user where a click was, so none may be sent."""
        window = await self.window("Small window")
        at = {"x": window.x + 100, "y": window.y + 68}
        told = [await self.refused("click", **at)]
        path = [[window.x + 70, window.y + 270], [window.x + 300, window.y + 370]]
        told.append(await self.refused("drag", path=path))
        assert not [e for e in self.events() if e["kind"] == "pressed"], self.events()
        await self.do("key", keys="a")
        await asyncio.sleep(0.5)
        return told, self.events()

    async def website(self):
        began = len(self.page.events)
        address = self.page.address
        said = await self.do("open", text="Safari", arguments=address, timeout=30)
        await self.until(lambda: self.page.of("ready"), 30)
        await asyncio.sleep(2)
        assert self.page.events[began:], (said, await self.screen.windows())
        assert self.api.front() == self.users, self.front.changes
        return said, await self.window("Trial page"), self.page.events[began:]

    async def _on_page(self, x: int, y: int) -> dict[str, int]:
        """A point of the page, which lies at the lower edge of its window."""
        window, ready = await self.window("Trial page"), self.page.of("ready")[-1]
        return {"x": window.x + x, "y": window.y + ready["chrome"] + y}

    async def mouse_in_a_page(self):
        await self.do("click", **await self._on_page(100, 40))
        await self.do("click", **await self._on_page(120, 240))
        await self.do("click", count=2, **await self._on_page(220, 250))
        a, b = await self._on_page(70, 240), await self._on_page(320, 340)
        await self.do("drag", path=[[a["x"], a["y"]], [b["x"], b["y"]]])
        await self.do("scroll", dy=5, **await self._on_page(120, 240))
        await asyncio.sleep(1)
        await self.do("scroll", dy=-50, **await self._on_page(120, 240))
        await asyncio.sleep(1)
        kinds = [event["kind"] for event in self.page.events]
        said = {kind: kinds.count(kind) for kind in kinds}
        clicks = self.page.of("mousedown")
        assert "pressed" in kinds and clicks, said
        assert abs(clicks[0]["x"] - 100) < 4 and abs(clicks[0]["y"] - 50) < 4, clicks[0]
        assert {"dblclick", "mousemove", "scroll"} <= set(kinds), said
        return said, clicks, self.page.of("mousemove")[:3]

    async def pinyin_in_a_page(self):
        on = await self.person("--method", "com.apple.inputmethod.SCIM")
        await self.do("click", **await self._on_page(200, 120))
        text = f"nihao shijie {CHINESE}"
        said = await self.do("type", text=text)
        await self.do("key", keys="a")
        await self.do("key", keys="*")
        await asyncio.sleep(1)
        texts = [event["text"] for event in self.page.of("input")]
        after = await self.person("--method", "?")
        assert texts and texts[-1] == f"{text}a*", (texts[-3:], said)
        assert "SCIM" in after, after
        return on, said, after

    async def menu_under_the_pointer(self):
        """It would come up in front of the user, so none is opened."""
        await self.screen.show("note")
        window = await self.window("note")
        before = {w.id for w in self.api.windows()}
        at = {"x": window.x + 60, "y": window.y + FIRST_LINE}
        told = await self.refused("click", button="right", **at)
        assert "`menu` step" in told and "bring_to_front" not in told, told
        assert before == {w.id for w in self.api.windows()}, self.api.windows()
        return told

    async def back_to_plain(self):
        return await self.person("--method", "com.apple.keylayout.ABC")

    async def users_window(self):
        assert await self.screen.show("letter")
        place = [w.box for w in self.api.windows() if "letter" in w.title]
        await self.do("key", keys="cmd+down")
        await self.do("type", text="signed by the creature")
        await self.do("key", keys="cmd+s")
        await asyncio.sleep(1)
        text = (self.folder / "letter.txt").read_text(encoding="utf-8")
        assert text.endswith("signed by the creature"), text
        assert place == [w.box for w in self.api.windows() if "letter" in w.title]
        return self.screen.at_work

    async def waits_for_the_user(self):
        typing = asyncio.create_task(
            self.person("--press", *["h"] * 12, "--pause", "0.2")
        )
        await asyncio.sleep(1.5)
        try:
            await self.do("type", text="X")
        except UserWorksHereError as busy:
            return str(busy)
        finally:
            await typing
        raise AssertionError("it typed while the user typed")

    async def quits_nothing_of_the_user(self):
        try:
            await self.do("key", keys="cmd+q")
        except ScreenError as exc:
            assert self.api.path(self.users), "TextEdit of the user is gone"
            return str(exc)
        raise AssertionError("cmd+q was sent to the program of the user")

    def _write_parts(self, name: str, text: str) -> None:
        (self.report.folder / f"{name}.txt").write_text(text, encoding="utf-8")

    async def _panel(self, name: str):
        """An Open panel of the program at work, with all that is in it written down."""
        before = {window.id for window in await self.screen.windows()}
        await self.do("key", keys="cmd+o")
        await asyncio.sleep(2)
        there = await self.screen.windows()
        panel = next((w for w in there if w.id not in before), None)
        assert panel, there
        shown = next(w for w in self.api.windows() if str(w.id) == panel.id)
        self._write_parts(f"parts-{name}", of_program(shown.process))
        await self.pictures(name)
        return panel, shown

    async def dialog(self):
        """An Open panel, which another program of macOS draws."""
        (self.folder / "other.txt").write_text("from the panel", encoding="utf-8")
        await self.screen.show("note")
        panel, _ = await self._panel("open-panel")
        said = await self.do("key", keys="escape")
        await asyncio.sleep(1)
        left = [w.id for w in await self.screen.windows()]
        assert panel.id not in left, (said, left)
        return panel, left

    async def opens_from_a_dialog(self):
        """A click chooses the file, and Return opens it."""
        if not self.reads_words:
            return "the place of the file is not known without reading words"
        await self.screen.show("note")
        panel, shown = await self._panel("open-panel-to-choose-in")
        try:
            there = [
                line for line in await self.screen.words() if "other.txt" in line.text
            ]
            if not there:
                return "the panel shows another folder", await self.words()
            line = there[-1]
            at = {"x": line.x + line.width // 2, "y": line.y + line.height // 2}
            on_monitor = (
                shown.box[0] + at["x"] - panel.x,
                shown.box[1] + at["y"] - panel.y,
            )
            self._write_parts("parts-at-the-file", parts_at(shown.process, *on_monitor))
            await self.do("click", **at)
            await asyncio.sleep(1)
            await self.pictures("chosen-in-the-panel")
            said = await self.do("key", keys="enter")
            await asyncio.sleep(2)
            return said, line, await self.window("other.txt")
        finally:
            if any(w.id == panel.id for w in await self.screen.windows()):
                await self.screen.show(panel.title)
                await self.do("key", keys="escape")

    async def saves_a_new_document(self):
        """The dialog hangs on its window, and the creature sees and names the file."""
        await self.screen.show("note")
        await self.do("key", keys="cmd+n")
        await asyncio.sleep(1)
        await self.do("type", text="a new one")
        await self.do("key", keys="cmd+s")
        await asyncio.sleep(2)
        await self.pictures("save-panel")
        sheet = next(w for w in await self.screen.windows() if w.active)
        shown = next(w for w in self.api.windows() if str(w.id) == sheet.id)
        self._write_parts("parts-save-panel", of_program(shown.process))
        inside = [sheet.x, sheet.y, sheet.width, sheet.height]
        words = (
            [line.text for line in await self.screen.words(inside)]
            if (self.reads_words)
            else [SAVE[0]]
        )
        named = await self.do("type", text="trial-named")
        await self.pictures("save-panel-with-a-name")
        saved = await self.do("key", keys="enter")
        await asyncio.sleep(2)
        places = (self.folder, *(Path.home() / one for one in ("Documents", "Desktop")))
        files = [str(f) for one in places for f in one.glob("trial-named*")]
        assert files, (named, saved, await self.screen.windows())
        assert any(one in word for word in words for one in SAVE), words
        return files, named, saved, words

    async def live(self):
        """How often the live picture comes while a window changes, as MB and count."""
        pictures, until = 0, time.monotonic() + 5
        size = 0
        await self.screen.show("note")
        typing = asyncio.create_task(self.do("type", text="live " * 20, ms=40))
        while time.monotonic() < until:
            shown = await self.screen.view(fit=(1200, 800), wait=0.5)
            pictures += shown is not None
            size += len(shown or b"")
        await typing
        assert pictures > 3, pictures
        return {"pictures in 5 s": pictures, "kB": size // 1000, "slow": True}

    async def calculator(self):
        said = await self.do("open", text="Calculator")
        await asyncio.sleep(2)
        for key in ("7", "*", "6", "enter", "cmd+c"):
            await self.do("key", keys=key)
        await asyncio.sleep(1)
        result = subprocess.run(["/usr/bin/pbpaste"], capture_output=True, text=True)
        assert result.stdout.strip() == "42", result.stdout
        return said

    async def ktui(self):
        """ktui in Terminal, as a user has it open, used by the creature on request."""
        start = self.folder / "ktui.command"
        script = HERE / "ktui_here.py"
        start.write_text(
            f"#!/bin/bash\nexport KT_CONFIG_DIR={self.folder / 'kt'}\nclear\n"
            f"printf '\\033]0;ktui trial\\007'\nPYTHONPATH={os.environ['PYTHONPATH']} "
            f"exec {sys.executable} {script} {self.folder} "
            f"2> {self.report.folder / 'ktui-errors.txt'}\n"
        )
        start.chmod(0o755)
        before = {w.id for w in self.api.windows()}
        subprocess.run(["/usr/bin/open", "-a", "Terminal", start], check=True)
        await asyncio.sleep(12)
        others = await self.screen.others()
        new = [w for w in self.api.windows() if w.id not in before and w.layer == 0]
        theirs = [w for w in new if TERMINAL in self.api.path(w.process)]
        assert theirs, others
        assert await self.screen.show(theirs[0].title), (theirs, others)
        await asyncio.sleep(3)
        await self.do("type", text="hello 你好")
        await self.pictures("ktui-typed")
        await self.do("key", keys="enter")
        await asyncio.sleep(4)
        words = await self.words() if self.reads_words else []
        await self.pictures("ktui-answered")
        await self.do("type", text="/exit")
        await self.do("key", keys="enter")
        await asyncio.sleep(4)
        assert (self.folder / "ktui-ended").exists(), words
        return words

    async def ends(self):
        """An unsaved document of the creature stays and asks; the user's are untouched."""
        await self.do("open", text=TEXTEDIT)
        await self.do("key", keys="cmd+n")
        await asyncio.sleep(1)
        await self.do("type", text="not saved")
        before = [(w.owner, w.title) for w in self.api.windows() if w.layer == 0]
        await self.pictures("before-the-end")
        began = time.monotonic()
        await self.place.stop(self.desk)
        after = [(w.owner, w.title) for w in self.api.windows() if w.layer == 0]
        assert any("letter" in title for _, title in after), after
        assert not any("Small window" in title for _, title in after), after
        unnamed = [title for _, title in after if any(one in title for one in UNNAMED)]
        assert unnamed, (before, after)
        await self.pictures("asks-about-the-unsaved-one")
        return {"before": before, "after": after, "s": time.monotonic() - began}

    async def run(self) -> int:
        self.front.start()
        for does in (
            *(self.system, self.set_up, self.user_begins, self.open_desk),
            *(self.opens_beside, self.types, self.chooses_from_the_menu),
            *(
                self.keys_and_a_drag,
                self.text_right_after_keys,
                self.long_text,
                self.scrolls,
                self.reads,
            ),
            *(self.pinyin_in_a_native_field, self.back_to_plain),
            *(self.menu_under_the_pointer, self.live, self.dialog),
            *(self.opens_from_a_dialog, self.saves_a_new_document),
            *(self.small_window, self.tk_is_told_apart, self.website),
            *(self.mouse_in_a_page, self.pinyin_in_a_page, self.back_to_plain),
            *(self.users_window, self.waits_for_the_user),
            *(self.quits_nothing_of_the_user, self.calculator),
            *(self.hears, self.ktui, self.ends),
        ):
            await self.check(does.__name__.replace("_", " "), does)
        self.report.facts["events"] = self.events()
        self.report.facts["page"] = self.page.events[-200:]
        self.report.write()
        return self.report.failed


def _write_tone(path: Path, tone: int, seconds: int = 20) -> None:
    turn = 2 * math.pi * tone / RATE
    samples = array("h", (round(8000 * math.sin(turn * n)) for n in range(RATE)))
    with wave.open(str(path), "wb") as file:
        file.setparams((1, 2, RATE, 0, "NONE", ""))
        file.writeframes(samples.tobytes() * seconds)


def _loudness(sound: array, tone: int) -> float:
    """How strongly ``tone`` sounds in it, as the height of its wave."""
    turn = 2 * math.pi * tone / RATE
    parts = (sum(s * way(turn * n) for n, s in enumerate(sound)) for way in WAYS)
    return 2 * math.hypot(*parts) / max(1, len(sound))


def main() -> None:
    only_on_a_runner()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    out = parser.parse_args().out.resolve()
    failed = asyncio.run(Trial(out).run())
    shutil.rmtree(out / "place", ignore_errors=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
