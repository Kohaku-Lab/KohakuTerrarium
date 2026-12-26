"""The place ``windows.background``: getting the driver, and desks that only run."""

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.browser.errors import BrowserUnavailableError
from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.places.protocol import (
    CAN_SET_UP,
    NOT_HERE,
    READY,
    Desk,
    PlaceState,
)
from kohakuterrarium.computer.shared import reader_package
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.behind import package
from kohakuterrarium.computer.windows import place as module
from kohakuterrarium.computer.windows.place import WindowsPlace
from kohakuterrarium.utils.policies import FolderLimits
from tests.helpers.computer.fake_reader import serve_wheels, write_package, write_reader

# Answers like the hand, without any window.
HAND = """
import json, sys
for line in sys.stdin:
    asked = json.loads(line)
    said = {"id": asked["id"]}
    if asked["op"] == "size":
        said |= {"width": 1600, "height": 1000}
    if asked["op"] == "finish":
        said["left"] = []
    if asked["op"] == "step" and asked["step"]["do"] == "open":
        text, kept = asked["step"]["text"], asked["step"].get("kept")
        is_site = kept and text.startswith("https:")
        site = {"address": text, "bounds": [10, 20, 1280, 900]}
        note = {"browser": site} if is_site else {"text": f"{text} is open"}
        said["note"] = note
    if asked["op"] == "picture":
        said["data"] = "%s"
    if asked["op"] == "view":
        said |= {"number": 1, "data": None if asked["seen"] == 1 else "%s"}
        said["slow"] = False
    if asked["op"] == "words":
        word = {"text": "Save", "x": 7, "y": 8, "width": 30, "height": 9}
        said["words"] = [{**word, "parts": [word]}]
    print(json.dumps(said), flush=True)
"""
PNG = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9Q"
    "DwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


@pytest.fixture
def broken():
    """The packages that cannot be fetched."""
    return set()


@pytest.fixture
def started():
    return []


@pytest.fixture
def place(tmp_path, monkeypatch, started, broken):
    monkeypatch.setattr(
        module, "sys", SimpleNamespace(platform="win32", executable=sys.executable)
    )
    monkeypatch.setattr(package.platform, "machine", lambda: "AMD64")
    here = SimpleNamespace(platform="win32", version_info=(3, 13))
    monkeypatch.setattr(reader_package, "sys", here)

    monkeypatch.setattr(module, "runtime_there", lambda python: True)
    serve_wheels(monkeypatch, broken)

    async def start(folder: Path, environment):
        started.append((folder, environment))
        return await HandConnection.start(
            [sys.executable, "-c", HAND % (PNG, PNG)], folder
        )

    return WindowsPlace(tmp_path / "windows", start)


async def test_it_gets_its_programs_once_and_deletes_them(place):
    said = []
    assert (await place.state()).status == CAN_SET_UP
    await place.set_up(said.append)
    assert said[0] == "downloading cua-driver, 31 of 31 MB"
    assert (await place.state()).status == READY and place.features.words
    kept = {path.name for path in place.folder.iterdir()}
    assert kept == {place.package.path.name, place.reader.path.name}
    await place.clear()
    assert (await place.state()).status == CAN_SET_UP and not place.features.words


@pytest.mark.parametrize("missing", ["onnxruntime", "rapidocr"])
async def test_without_the_reader_it_works_and_can_get_it(place, broken, missing):
    broken.add(missing)
    with pytest.raises(PlaceUnavailableError, match="could not get"):
        await place.set_up(lambda said: None)
    state = await place.state()
    assert (state.status, state.reason) == (READY, "words_missing")
    assert "could not get" in state.detail and not place.features.words
    broken.clear()
    await place.set_up(lambda said: None)
    assert await place.state() == PlaceState(READY) and place.features.words


async def test_without_the_runtime_of_microsoft_it_works_and_says_where_it_is(
    place, monkeypatch
):
    monkeypatch.setattr(module, "runtime_there", lambda python: False)
    # the reader is what is missing first; the runtime alone would not help
    assert (await place.state()).status == CAN_SET_UP
    await place.set_up(lambda stage: None)
    state = await place.state()
    assert (state.status, state.reason) == (READY, "runtime_missing")
    assert state.detail.startswith("https://aka.ms/")
    assert not place.features.words and state.detail in place.features.about
    monkeypatch.setattr(module, "runtime_there", lambda python: True)
    assert await place.state() == PlaceState(READY) and place.features.words


async def test_the_driver_is_needed(place, broken):
    broken.add("cua_driver")
    with pytest.raises(PlaceUnavailableError):
        await place.set_up(lambda said: None)
    assert (await place.state()).status == CAN_SET_UP


async def test_it_is_not_there_elsewhere(place, monkeypatch):
    monkeypatch.setattr(package.platform, "machine", lambda: "riscv64")
    assert (await place.state()).reason == "no_driver"
    monkeypatch.setattr(module, "sys", SimpleNamespace(platform="linux"))
    state = await place.state()
    assert (state.status, state.reason) == (NOT_HERE, "not_windows")


async def test_two_screens_of_a_desk_share_one_hand(place, started, tmp_path):
    desk = Desk("s", "painter", tmp_path)
    screen, viewer = await place.open(desk), await place.open(desk)
    assert len(started) == 1 and screen.size == (1600, 1000)
    assert await viewer.view() and await viewer.view() is None
    assert await viewer.view(fresh=True)
    (line,) = await screen.words()
    assert (line.text, line.center, line.parts[0].text) == ("Save", (22, 12), "Save")
    await viewer.close()
    assert screen.alive
    (listed,) = await place.desks()
    assert (listed.creature, listed.running) == ("painter", True)
    await place.stop(desk)
    assert not screen.alive and await place.desks() == []


async def test_a_hand_that_ended_is_started_again(place, started, tmp_path):
    desk = Desk("s", "painter", tmp_path)
    screen = await place.open(desk)
    screen._hand._process.kill()
    await screen._hand._process.wait()
    assert (await place.open(desk)).alive and len(started) == 2
    await place.stop(desk)


async def test_programs_see_no_keys_and_the_driver_tells_nobody(
    place, started, tmp_path, monkeypatch
):
    monkeypatch.setenv("SOME_API_KEY", "secret")
    desk = Desk("s", "painter", tmp_path)
    await place.open(desk)
    folder, environment = started[0]
    assert folder == tmp_path and "secret" not in json.dumps(environment)
    assert environment["CUA_DRIVER_RS_TELEMETRY_ENABLED"] == "false"
    assert str(place.package.path) in environment["PYTHONPATH"]
    await place.stop(desk)


async def test_it_cannot_keep_programs_from_the_network(place, started, tmp_path):
    with pytest.raises(PlaceUnavailableError, match="network"):
        await place.open(Desk("s", "painter", tmp_path, network=False))
    assert not started


class Browser:
    """KohakuTerrarium's own, and its windows as ``address: open``."""

    fresh, fault = False, None

    def __init__(self):
        self.windows = {}

    async def __call__(self, address, bounds, *, around, downloads):
        async with around():
            if self.fault:
                raise self.fault
            self.windows[address] = True
            self.bounds, self.downloads = bounds, downloads

        async def close():
            self.windows[address] = False

        return SimpleNamespace(close=close)


async def test_a_website_opens_in_the_browser_of_kohakuterrarium(place, tmp_path):
    browser, site = Browser(), {"do": "open", "text": "https://example.com"}
    parts = [browser]
    screen = await place.open(Desk("s", "painter", tmp_path, browser=lambda: parts[0]))
    assert "not the user's" in (await screen.perform(site))["text"]
    assert browser.windows == {"https://example.com": True}
    assert browser.bounds == (10, 20, 1280, 900)
    assert browser.downloads.parent == tmp_path
    said = await screen.perform({"do": "open", "text": "notepad"})
    assert said["text"] == "notepad is open" and len(browser.windows) == 1

    # the user is signing in there: their own opens, and the creature knows it
    browser.fault = BrowserUnavailableError("the user is signing in")
    said = (await screen.perform(site))["text"]
    assert "the user is signing in" in said and "browser of the user" in said
    # the user took the browser from the creature
    parts[0] = None
    assert (await screen.perform(site))["text"] == "https://example.com is open"
    await place.stop(Desk("s", "painter", tmp_path))
    assert browser.windows == {"https://example.com": False}


DRIVER = """
class CuaDriver:
    @classmethod
    def create(cls):
        return cls()

    async def call_tool(self, *args, **values):
        return self
"""


@pytest.mark.skipif(sys.platform != "win32", reason="the hand runs on Windows")
@pytest.mark.skipif(
    reader_package.runtime_for_here() is None, reason="no reader for this Python"
)
async def test_the_real_hand_answers_its_first_reading(tmp_path):
    """On Windows, a library loaded while a thread waits for the input never loads."""
    place, desk = WindowsPlace(tmp_path / "windows"), Desk("s", "reader", tmp_path)
    write_package(place.package.path, "cua_driver", DRIVER)
    write_reader(place.reader)
    try:
        screen = await asyncio.wait_for(place.open(desk), 30)
        assert await asyncio.wait_for(screen.words(), 10) == []
    finally:
        await place.stop(desk)


@pytest.mark.parametrize(
    ("limits", "why"),
    [
        (FolderLimits(network=False), "from the network"),
        (FolderLimits(confined=True), "what programs write"),
    ],
)
async def test_what_it_cannot_hold_is_refused_before_it_starts(
    place, started, limits, why
):
    with pytest.raises(PlaceUnavailableError, match=why):
        await place.open(Desk("s1", "alice", limits=limits))
    assert started == []
