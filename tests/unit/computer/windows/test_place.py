"""The place ``windows.background``: getting the driver, and desks that only run."""

import asyncio
import io
import json
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.places.protocol import (
    CAN_SET_UP,
    NOT_HERE,
    READY,
    Desk,
    PlaceState,
)
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.windows import package, reader
from kohakuterrarium.computer.windows import place as module
from kohakuterrarium.computer.windows.place import WindowsPlace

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
    if asked["op"] == "picture":
        said["data"] = "%s"
    if asked["op"] == "words":
        word = {"text": "Save", "x": 7, "y": 8, "width": 30, "height": 9}
        said["words"] = [{**word, "parts": [word]}]
    print(json.dumps(said), flush=True)
"""
PNG = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9Q"
    "DwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


WHEELS = {
    "cua_driver": ["cua_driver/__init__.py"],
    "onnxruntime": ["onnxruntime/__init__.py"],
    "rapidocr": [
        "rapidocr/main.py",
        *(f"rapidocr/models/{name}" for name in (reader.FINDS, reader.READS)),
        "rapidocr-3.dist-info/licenses/LICENSE",
    ],
}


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
    monkeypatch.setattr(reader, "sys", SimpleNamespace(version_info=(3, 13)))

    async def fetch(url, target, checksum, progress):
        name = url.rpartition("/")[2].partition("-")[0]
        if name in broken:
            raise PlaceUnavailableError(f"could not get {url}")
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as archive:
            for path in WHEELS[name]:
                archive.writestr(path, "")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(packed.getvalue())
        progress(31_000_000)

    monkeypatch.setattr(package, "fetch_file", fetch)

    async def start(folder: Path, environment):
        started.append((folder, environment))
        return await HandConnection.start([sys.executable, "-c", HAND % PNG], folder)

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


DRIVER = """
class CuaDriver:
    @classmethod
    def create(cls):
        return cls()

    async def call_tool(self, *args, **values):
        return self
"""
# Finds nothing in any picture.
RUNTIME = """
import numpy
from types import SimpleNamespace

def disable_telemetry_events():
    pass

class SessionOptions:
    def add_session_config_entry(self, *args):
        pass

class InferenceSession:
    def __init__(self, *args, **values):
        pass

    def get_inputs(self):
        return [SimpleNamespace(name="x")]

    def get_modelmeta(self):
        return SimpleNamespace(custom_metadata_map={"character": "a"})

    def run(self, names, given):
        return [numpy.zeros_like(given["x"][:, :1])]
"""


@pytest.mark.skipif(sys.platform != "win32", reason="the hand runs on Windows")
async def test_the_real_hand_answers_its_first_reading(tmp_path):
    """On Windows, a library loaded while a thread waits for the input never loads."""
    place, desk = WindowsPlace(tmp_path / "windows"), Desk("s", "reader", tmp_path)
    for package_path, name, code in (
        (place.package.path, "cua_driver", DRIVER),
        (place.reader.path, "onnxruntime", RUNTIME),
    ):
        (package_path / name).mkdir(parents=True)
        (package_path / name / "__init__.py").write_text(code, encoding="utf-8")
    place.reader.networks.mkdir()
    for name in (reader.FINDS, reader.READS):
        (place.reader.networks / name).write_bytes(b"")
    try:
        screen = await asyncio.wait_for(place.open(desk), 30)
        assert await asyncio.wait_for(screen.words(), 10) == []
    finally:
        await place.stop(desk)
