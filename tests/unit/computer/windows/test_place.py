"""The place ``windows.background``: getting the driver, and desks that only run."""

import io
import json
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.places.protocol import CAN_SET_UP, NOT_HERE, READY, Desk
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.windows import package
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
    print(json.dumps(said), flush=True)
"""
PNG = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9Q"
    "DwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


@pytest.fixture
def started():
    return []


@pytest.fixture
def place(tmp_path, monkeypatch, started):
    monkeypatch.setattr(
        module, "sys", SimpleNamespace(platform="win32", executable=sys.executable)
    )
    monkeypatch.setattr(package.platform, "machine", lambda: "AMD64")

    async def fetch(url, target, checksum, progress):
        assert checksum == package.WHEELS["amd64"].sha256 and url.endswith("amd64.whl")
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as archive:
            archive.writestr("cua_driver/__init__.py", "")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(packed.getvalue())
        progress(31_000_000)

    monkeypatch.setattr(package, "fetch_file", fetch)

    async def start(folder: Path, environment):
        started.append((folder, environment))
        return await HandConnection.start([sys.executable, "-c", HAND % PNG], folder)

    return WindowsPlace(tmp_path / "windows", start)


async def test_it_gets_the_driver_once_and_deletes_it(place):
    said = []
    assert (await place.state()).status == CAN_SET_UP
    await place.set_up(said.append)
    assert said == ["downloading cua-driver, 31 of 31 MB"]
    assert (await place.state()).status == READY
    assert [path.name for path in place.folder.iterdir()] == [place.package.path.name]
    await place.clear()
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
