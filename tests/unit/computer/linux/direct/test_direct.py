"""The direct Linux place: what it needs, and real desks where the programs are."""

import importlib.util
import shutil
import sys

import pytest

from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.linux.direct import place as place_module
from kohakuterrarium.computer.linux.direct.place import PROGRAMS, DirectPlace
from kohakuterrarium.computer.places.protocol import NOT_HERE, READY, Desk
from kohakuterrarium.computer.session import ComputerSession

RUNS_HERE = (
    sys.platform.startswith("linux")
    and all(shutil.which(name) for name in PROGRAMS)
    and importlib.util.find_spec("Xlib") is not None
)


@pytest.fixture
def linux(monkeypatch):
    monkeypatch.setattr(place_module.sys, "platform", "linux")
    monkeypatch.setattr(place_module.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(place_module.importlib.util, "find_spec", lambda name: object())


async def test_it_says_what_is_missing_and_how_to_get_it(linux, monkeypatch, tmp_path):
    place = DirectPlace(tmp_path)
    assert (await place.state()).status == READY
    there = {"xset", "tint2", "dbus-launch", "xdpyinfo"}
    monkeypatch.setattr(
        place_module.shutil, "which", lambda name: name if name in there else None
    )
    state = await place.state()
    assert (state.status, state.reason) == (NOT_HERE, "programs_missing")
    assert state.detail.endswith("sudo apt-get install -y xvfb openbox")
    with pytest.raises(PlaceUnavailableError, match="Xvfb, openbox"):
        await place.set_up(lambda stage: None)
    monkeypatch.setattr(place_module.sys, "platform", "win32")
    assert (await place.state()).reason == "not_linux"


async def test_a_desk_without_network_is_refused_not_given_one(linux, tmp_path):
    with pytest.raises(PlaceUnavailableError, match="cannot keep a desktop from"):
        await DirectPlace(tmp_path).open(Desk("s1", "alice", network=False))
    assert list(tmp_path.iterdir()) == []


@pytest.mark.skipif(not RUNS_HERE, reason="needs Linux with a virtual screen")
async def test_two_desks_and_a_stop_that_keeps_the_files(tmp_path, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "sk-1")
    place = DirectPlace(tmp_path)
    alice = ComputerSession(place, Desk("s1", "alice"))
    bob = ComputerSession(place, Desk("s1", "bob"))
    code = "env | grep -c SECRET; echo $DISPLAY > ~/screen"
    write = [{"do": "run", "language": "bash", "code": code}]
    try:
        for session in (alice, bob):
            done = await session.do(write)
            assert done.report.notes[0].endswith("0")
        homes = [tmp_path / place.desk_id(s.desk) / "home" for s in (alice, bob)]
        screens = {(home / "screen").read_text() for home in homes}
        assert len(screens) == 2
        await alice.stop()
        states = {desk.creature: desk.running for desk in await place.desks()}
        assert states == {"alice": False, "bob": True}
        assert (homes[0] / "screen").exists()
        assert (await alice.look()).size == (1280, 800)
    finally:
        await place.clear()
    assert await place.desks() == []
