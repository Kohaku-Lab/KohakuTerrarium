"""The direct Linux place: what it needs, and real desks where the programs are."""

import asyncio
import importlib.util
import io
import shutil
import sys
from types import SimpleNamespace

import pytest
from PIL import Image

from kohakuterrarium.builtins.plugins.sandbox import plugin as sandbox
from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin
from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.linux.direct import place as place_module
from kohakuterrarium.computer.linux.direct.place import PROGRAMS, DirectPlace
from kohakuterrarium.computer.linux.direct.sound import output_here
from kohakuterrarium.computer.places.protocol import (
    CAN_SET_UP,
    NOT_HERE,
    READY,
    Desk,
    PlaceState,
)
from kohakuterrarium.computer.session import ComputerSession
from kohakuterrarium.computer.shared import reader_package
from tests.helpers.computer.fake_reader import serve_wheels, write_reader

RUNS_HERE = (
    sys.platform.startswith("linux")
    and all(shutil.which(name) for name in PROGRAMS)
    and importlib.util.find_spec("Xlib") is not None
)

# A script that opens a program, holds a button and a key, and does not end.
HOLDS = """
import subprocess, time
from Xlib import X, display
from Xlib.ext import xtest
subprocess.Popen(["xev"], stdout=subprocess.DEVNULL)
screen = display.Display()
xtest.fake_input(screen, X.ButtonPress, 1)
xtest.fake_input(screen, X.KeyPress, screen.keysym_to_keycode(ord("a")))
screen.sync()
time.sleep(60)
"""
PRESSED = """
from Xlib import display
screen = display.Display()
print(screen.screen().root.query_pointer().mask & 0x700, sum(screen.query_keymap()))
"""


@pytest.fixture
def linux(monkeypatch):
    monkeypatch.setattr(place_module.sys, "platform", "linux")
    monkeypatch.setattr(place_module.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(place_module.importlib.util, "find_spec", lambda name: object())
    has(monkeypatch)


def has(
    monkeypatch,
    platform="linux",
    machine="x86_64",
    libc=("glibc", "2.36"),
    bits=64,
    macos="",
):
    """Make this look like another computer to what chooses the runtime."""
    size = 2 ** (bits - 1) - 1
    here = SimpleNamespace(platform=platform, version_info=(3, 13), maxsize=size)
    monkeypatch.setattr(reader_package, "sys", here)
    known = SimpleNamespace(
        machine=lambda: machine, libc_ver=lambda: libc, mac_ver=lambda: (macos,)
    )
    monkeypatch.setattr(reader_package, "platform", known)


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


async def test_it_gets_what_reads_words_and_works_without(linux, monkeypatch, tmp_path):
    place, broken = DirectPlace(tmp_path), {"rapidocr"}
    serve_wheels(monkeypatch, broken)
    assert (await place.state()).reason == "reader_missing"
    with pytest.raises(PlaceUnavailableError, match="could not get"):
        await place.set_up(lambda stage: None)
    state = await place.state()
    assert (state.status, state.reason) == (READY, "reader_missing")
    assert "rapidocr" in state.detail and not place.features.installs
    broken.clear()
    await place.set_up(lambda stage: None)
    assert await place.state() == PlaceState(READY) and place.features.installs
    assert [path.name for path in place.reader.path.parent.iterdir()] == [
        place.reader.path.name
    ]
    await place.clear()
    assert (await place.state()).reason == "reader_missing"


@pytest.mark.parametrize("missing", ["python_xlib", "six"])
async def test_it_cannot_work_before_its_hand_is_there(
    linux, monkeypatch, tmp_path, missing
):
    monkeypatch.setattr(place_module.importlib.util, "find_spec", lambda name: None)
    place, broken = DirectPlace(tmp_path), {missing}
    serve_wheels(monkeypatch, broken)
    assert (await place.state()).status == CAN_SET_UP
    with pytest.raises(PlaceUnavailableError, match="could not get"):
        await place.set_up(lambda stage: None)
    state = await place.state()
    assert (state.status, state.reason) == (CAN_SET_UP, "hand_missing")
    assert missing in state.detail
    broken.clear()
    broken.add("onnxruntime")
    with pytest.raises(PlaceUnavailableError, match="onnxruntime"):
        await place.set_up(lambda stage: None)
    assert (await place.state()).reason == "reader_missing"
    broken.clear()
    await place.set_up(lambda stage: None)
    assert await place.state() == PlaceState(READY)
    assert {"Xlib", "six.py"} <= {path.name for path in place.xlib.path.iterdir()}
    await place.clear()
    assert (await place.state()).status == CAN_SET_UP and not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    ("computer", "wheel"),
    [
        ({}, "cp313-cp313-manylinux_2_28_x86_64"),
        ({"machine": "aarch64"}, "cp313-cp313-manylinux_2_28_aarch64"),
        ({"platform": "win32", "machine": "AMD64"}, "cp313-cp313-win_amd64"),
        ({"libc": ("glibc", "2.27")}, None),
        ({"libc": ("", "")}, None),
        ({"machine": "aarch64", "bits": 32}, None),
        (
            {"platform": "darwin", "machine": "arm64", "macos": "14.5"},
            "cp313-cp313-macosx_14_0_arm64",
        ),
        ({"platform": "darwin", "machine": "arm64", "macos": "13.6"}, None),
        ({"platform": "darwin", "machine": "x86_64", "macos": "14.5"}, None),
    ],
)
def test_only_a_runtime_that_starts_here_is_fetched(monkeypatch, computer, wheel):
    has(monkeypatch, **computer)
    found = reader_package.runtime_for_here()
    assert (found and found.url.endswith(f"-{wheel}.whl")) == (wheel and True)


async def test_a_desk_without_network_is_refused_not_given_one(linux, tmp_path):
    with pytest.raises(PlaceUnavailableError, match="cannot keep a desktop from"):
        await DirectPlace(tmp_path).open(Desk("s1", "alice", network=False))
    assert list(tmp_path.iterdir()) == []


async def test_a_desk_that_no_rule_can_hold_is_refused_when_one_must(
    linux, monkeypatch, tmp_path
):
    monkeypatch.setattr(sandbox, "confinement_backend", lambda: None)
    rules = SandboxPlugin(os_enforce="require")
    desk = Desk("s1", "alice", folder=tmp_path, programs=rules)
    with pytest.raises(PlaceUnavailableError, match="kernel sandbox"):
        await DirectPlace(tmp_path / "desks").open(desk)


async def _a_view_waits_for_the_screen(viewer, session):
    """It ends with what is drawn, and for a step of its own connection."""
    paint = {"do": "run", "language": "bash", "code": "xsetroot -solid '#c03020'"}
    assert await viewer.view(fresh=True) is not None
    async with asyncio.timeout(20):
        while await viewer.view(wait=0.5) is not None:
            pass
        waiting = asyncio.create_task(viewer.view(wait=60, fit=(320, 320)))
        await session.do([paint])
        shown = Image.open(io.BytesIO(await waiting))
        assert shown.size == (320, 200)
        red, green, _ = shown.convert("RGB").getpixel((5, 100))
        assert red > 150 > 80 > green
        while await viewer.view(wait=0.5) is not None:
            pass
        waiting = asyncio.create_task(viewer.view(wait=60))
        await asyncio.sleep(0.1)
        await viewer.perform({"do": "key", "keys": "f9"})
        assert await waiting is None
    await viewer.close()


@pytest.mark.parametrize(
    ("there", "users_server", "deaf", "way"),
    [
        ({"parec", "pulseaudio"}, True, "", "server"),
        ({"parec"}, True, "", "output"),
        ({"parec"}, False, "sound_server_missing", ""),
        ({"pulseaudio"}, False, "sound_recorder_missing", ""),
        (set(), True, "sound_recorder_missing", ""),
    ],
)
def test_a_desk_is_heard_with_what_the_computer_has(
    linux, monkeypatch, tmp_path, there, users_server, deaf, way
):
    """A server of its own comes first, as it leaves the user's alone."""
    monkeypatch.setattr(
        place_module.shutil, "which", lambda name: name if name in there else None
    )
    monkeypatch.delenv("PULSE_SERVER", raising=False)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    if users_server:
        (tmp_path / "pulse").mkdir()
        (tmp_path / "pulse" / "native").touch()
    features = DirectPlace(tmp_path / "desks").features
    assert (features.deaf, "listen" in features.steps) == (deaf, not deaf)
    known = output_here().environment(tmp_path / "run", "kt-desk")
    assert known.get("KT_SOUND", "") == way
    # the programs of the desk never play into the output the user hears
    assert ("PULSE_SINK" in known) == (way == "output")


@pytest.mark.skipif(not RUNS_HERE, reason="needs Linux with a virtual screen")
async def test_two_desks_and_a_stop_that_keeps_the_files(tmp_path, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "sk-1")
    place = DirectPlace(tmp_path)
    write_reader(place.reader)
    alice = ComputerSession(place, Desk("s1", "alice"))
    bob = ComputerSession(place, Desk("s1", "bob"))
    code = "env | grep -Ec 'SECRET|PYTHONPATH'; echo $DISPLAY > ~/screen"
    write = [{"do": "run", "language": "bash", "code": code}]
    try:
        for session in (alice, bob):
            done = await session.do(write)
            assert done.report.notes[0].endswith("0")
        assert await (await place.open(alice.desk)).words() == []
        held = [{"do": "run", "language": "python", "code": HOLDS, "timeout": 2}]
        stopped = await alice.do(held)
        alice.round += 1
        assert stopped.report.stopped and stopped.report.opened == ["Event Tester"]
        asked = {"do": "run", "language": "python", "code": PRESSED}
        assert (await alice.do([asked])).report.notes == ["1 run: 0 0"]
        assert [w.title for w in (await alice.look()).windows] == ["Event Tester"]
        await _a_view_waits_for_the_screen(await place.open(bob.desk), bob)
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
