"""The place ``macos.background``: what macOS has to allow, and who is told what."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.plugins.sandbox import plugin as sandbox
from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin
from kohakuterrarium.computer.behind import package
from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.macos import place as module
from kohakuterrarium.computer.macos.hand.scripts import command_of
from kohakuterrarium.computer.macos.permissions import Permissions
from kohakuterrarium.computer.macos.place import MacPlace
from kohakuterrarium.computer.places.protocol import (
    CAN_SET_UP,
    NOT_HERE,
    READY,
    Desk,
    PlaceState,
)
from kohakuterrarium.computer.shared import reader_package
from kohakuterrarium.errors import InvalidRequestError
from tests.helpers.computer.fake_reader import serve_wheels


class FakeSwitches:
    """The two switches of macOS; ``opened`` are the pages the user was led to."""

    def __init__(self):
        self.on = {"accessibility": False, "screen": False}
        self.asked, self.opened, self.environments = [], [], []
        self.desktop = True

    async def __call__(self, command, environment):
        self.environments.append(dict(environment))
        if command[0].endswith("/open"):
            self.opened.append(command[1].rpartition("Privacy_")[2])
            return b""
        module = next(i for i, one in enumerate(command) if one.endswith(".asking"))
        self.asked += command[module + 1 :]
        said = {"app": "KohakuTerrarium", **self.on, "desktop": self.desktop}
        return json.dumps(said).encode()


@pytest.fixture
def switches(monkeypatch):
    monkeypatch.setattr("kohakuterrarium.computer.macos.permissions.KNOWN_FOR_S", 0)
    return FakeSwitches()


@pytest.fixture
def place(tmp_path, monkeypatch, switches):
    here = SimpleNamespace(
        platform="darwin", executable=sys.executable, version_info=(3, 13)
    )
    monkeypatch.setattr(module, "sys", here)
    monkeypatch.setattr(reader_package, "sys", here)
    monkeypatch.setattr(package.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(package.platform, "mac_ver", lambda: ("15.1", (), "arm64"))
    serve_wheels(monkeypatch, set())
    place = MacPlace(tmp_path / "macos")
    place._permissions = Permissions(place._environment, switches)
    return place


async def test_setting_up_leads_to_the_switches_and_it_works_once_they_are_on(
    place, switches
):
    assert (await place.state()).reason == "driver_missing"
    await place.set_up(lambda stage: None)
    # macOS asked for both, and the page of the first one is open
    assert switches.asked == ["accessibility", "screen"]
    assert switches.opened == ["Accessibility"]
    state = await place.state()
    assert (state.status, state.reason) == (CAN_SET_UP, "permissions_missing")
    assert "Accessibility and Screen" in state.told_creature
    assert "KohakuTerrarium under" in state.told_creature

    switches.on["accessibility"] = True
    assert await place.controls() == {"app": "KohakuTerrarium", **switches.on}
    assert "Accessibility and" not in (await place.state()).told_creature
    await place.control("screen", True)
    assert switches.opened == ["Accessibility", "ScreenCapture"]
    switches.on["screen"] = True
    assert await place.state() == PlaceState(READY) and place.features.words
    # one that is on already opens no page
    await place.control("screen", True)
    assert len(switches.opened) == 2
    # taken away again, as after an update of an app without a signature
    switches.on["accessibility"] = False
    assert (await place.state()).status == CAN_SET_UP


async def test_a_wrong_control_is_refused(place):
    for name, value in (("camera", True), ("screen", False)):
        with pytest.raises(InvalidRequestError):
            await place.control(name, value)


@pytest.mark.parametrize(
    "platform, release, desktop, reason",
    [
        ("win32", "", True, "not_macos"),
        ("darwin", "12.7", True, "macos_older"),
        ("darwin", "15.1", False, "no_desktop"),
    ],
)
async def test_where_it_cannot_be(
    place, switches, monkeypatch, platform, release, desktop, reason
):
    monkeypatch.setattr(module, "sys", SimpleNamespace(platform=platform))
    monkeypatch.setattr(module.platform, "mac_ver", lambda: (release, (), ""))
    switches.desktop = desktop
    state = await place.state()
    assert (state.status, state.reason) == (NOT_HERE, reason)


async def test_an_older_macos_works_without_words(place, switches, monkeypatch):
    monkeypatch.setattr(module.platform, "mac_ver", lambda: ("13.6", (), "arm64"))
    switches.on = dict.fromkeys(switches.on, True)
    await place.set_up(lambda stage: None)
    assert await place.state() == PlaceState(READY)
    assert not place.features.words and "cannot be read" in place.features.about


async def test_programs_see_no_keys_and_the_driver_stays_inside(tmp_path, monkeypatch):
    monkeypatch.setenv("SOME_API_KEY", "secret")
    started = []

    async def start(folder: Path, environment):
        started.append(environment)
        raise OSError

    place = MacPlace(tmp_path / "macos", start)
    with pytest.raises(OSError):
        await place.open(Desk("s", "painter", tmp_path))
    (environment,) = started
    assert "secret" not in json.dumps(environment)
    assert environment["CUA_DRIVER_EMBEDDED"] == "1"
    assert environment["CUA_DRIVER_RS_TELEMETRY_ENABLED"] == "false"
    assert environment["LANG"] and "/opt/homebrew/bin" in environment["PATH"]


@pytest.mark.parametrize("on", [True, False])
async def test_a_script_starts_behind_the_rule_of_the_sandbox(
    tmp_path, monkeypatch, on
):
    monkeypatch.setattr(sandbox, "confinement_backend", lambda: "seatbelt")
    given = {}

    async def start(folder, environment):
        given.update(environment)
        raise PlaceUnavailableError("only looked at")

    desk = Desk("s1", "alice", folder=tmp_path, programs=SandboxPlugin(enabled=on))
    with pytest.raises(PlaceUnavailableError, match="only looked at"):
        await MacPlace(tmp_path / "macos", start).open(desk)
    for name, value in given.items():
        monkeypatch.setenv(name, value)
    argv = command_of("bash", "echo x")
    assert argv[-3:] == ["/bin/bash", "-c", "echo x"]
    assert argv[0].endswith("sandbox-exec") is on
