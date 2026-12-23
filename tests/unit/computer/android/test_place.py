"""``AndroidPlace``: its state, the prepared phone, and the life of the copies."""

import asyncio

import pytest

from kohakuterrarium.computer.android.phone.files import BASE
from kohakuterrarium.computer.android.place import AndroidPlace
from kohakuterrarium.computer.android.sdk.packages import Host
from kohakuterrarium.computer.android.sdk.sdk import Sdk
from kohakuterrarium.computer.errors import PlaceUnavailableError, ScreenLostError
from kohakuterrarium.computer.places.protocol import (
    CAN_SET_UP,
    NOT_HERE,
    READY,
    Desk,
    Licensed,
    Place,
)

ALICE, BOB = Desk("s1", "alice"), Desk("s1", "bob")


async def ready(place) -> None:
    await place.set_up(lambda stage: None)


async def test_it_is_set_up_once_and_then_ready(place, android):
    assert isinstance(place, Place) and isinstance(place, Licensed)
    state = await place.state()
    assert (state.status, state.reason) == (CAN_SET_UP, "phone_missing")
    stages = []
    await place.set_up(stages.append)
    assert stages == ["starting Android for the first time"]
    assert (await place.state()).status == READY
    # the prepared phone sleeps, and nothing of Google's goes on running
    assert not android.phones and not android.adb_runs
    base = android.asleep[BASE]
    assert any("animation_scale 0" in command for command in base.said)
    started = len(android.started)
    await ready(place)
    assert len(android.started) == started


async def test_a_computer_without_a_graphics_card_draws_by_itself(place, android):
    android.cannot_draw = {"host"}
    await ready(place)
    assert place.files.about(BASE).drawing == "swiftshader_indirect"
    await place.open(ALICE)
    argv, _ = android.started[-1]
    assert argv[argv.index("-gpu") + 1] == "swiftshader_indirect"


async def test_a_start_that_fails_says_why(place, android):
    android.cannot_draw = {"host", "swiftshader_indirect"}
    with pytest.raises(PlaceUnavailableError, match="no graphics card"):
        await ready(place)
    state = await place.state()
    assert state.status == CAN_SET_UP and "no graphics card" in state.detail
    with pytest.raises(PlaceUnavailableError, match="not set up"):
        await place.open(ALICE)


async def test_what_this_computer_lacks_is_said_before_anything_is_fetched(
    android, tmp_path
):
    sdk = Sdk(tmp_path / "none", Host("windows", "x64"))
    place = AndroidPlace(tmp_path / "a", sdk, lambda: "turn it on in Windows")
    assert (await place.state()).reason == "sdk_missing"
    with pytest.raises(PlaceUnavailableError, match="turn it on in Windows"):
        await ready(place)
    other = AndroidPlace(tmp_path / "b", Sdk(tmp_path, Host("linux", "riscv")))
    assert (await other.state()).status == NOT_HERE


async def test_every_creature_has_a_phone_that_sleeps_and_wakes(place, android):
    await ready(place)
    alice, bob = await asyncio.gather(place.open(ALICE), place.open(BOB))
    assert len(android.phones) == 2
    assert alice.note != bob.note and " -s emulator-" in alice.note
    phones = {phone.name: phone for phone in android.phones.values()}
    mine = phones[place.desk_id(ALICE)]
    mine.activity = "app/.Game"
    listed = {desk.creature: desk for desk in await place.desks()}
    assert listed["alice"].running and listed["alice"].size_bytes > 0
    assert listed["alice"].session == "s1" and listed["alice"].created
    await place.stop(ALICE)
    assert not alice.alive and bob.alive
    assert android.adb_runs
    listed = {desk.creature: desk for desk in await place.desks(sizes=False)}
    assert (listed["alice"].running, listed["bob"].running) == (False, True)
    assert listed["alice"].size_bytes is None
    again = await place.open(ALICE)
    assert (await again.windows())[0].title == "app/app.Game"
    await place.stop(ALICE)
    await place.stop(BOB)
    assert not android.adb_runs


async def test_a_phone_that_an_earlier_run_left_is_used_and_ended(place, android):
    await ready(place)
    await place.open(ALICE)
    android.phone.activity = "app/.Game"
    started = len(android.started)
    later = AndroidPlace(place.folder, place.sdk, lambda: "")
    screen = await later.open(ALICE)
    assert (await screen.windows())[0].title == "app/app.Game"
    assert len(android.started) == started
    third = AndroidPlace(place.folder, place.sdk, lambda: "")
    await third.stop(ALICE)
    assert not android.phones
    # the first one notices, and starts it again where it fell asleep
    screen = await place.open(ALICE)
    assert (await screen.windows())[0].title == "app/app.Game"


async def test_a_crashed_phone_is_started_again(place, android):
    await ready(place)
    screen = await place.open(ALICE)
    android.lose(place.desk_id(ALICE), keep=False)
    with pytest.raises(ScreenLostError):
        await screen.picture()
    assert (await (await place.open(ALICE)).windows())[
        0
    ].title == "launcher/launcher.Main"


async def test_the_network_follows_the_choice_at_each_start(place, android):
    await ready(place)
    closed = Desk("s1", "alice", network=False)
    await place.open(closed)
    assert android.phone.walled and android.phone.user == "shell"
    await place.stop(closed)
    await place.open(ALICE)
    assert not android.phone.walled and android.phone.user == "shell"


async def test_deleting_leaves_the_others_and_clearing_leaves_nothing(place, android):
    await ready(place)
    await place.open(ALICE)
    await place.open(BOB)
    await place.remove(place.desk_id(ALICE))
    await place.remove("phone-of-nobody")
    await place.remove(BASE)
    assert [desk.creature for desk in await place.desks()] == ["bob"]
    assert [phone.name for phone in android.phones.values()] == [place.desk_id(BOB)]
    await place.clear()
    assert not android.phones and await place.desks() == []
    assert (await place.state()).reason == "sdk_missing"


async def test_a_full_disk_is_named_before_the_copy(place, android, monkeypatch):
    await ready(place)
    usage = type("Usage", (), {"free": 5_000_000})
    monkeypatch.setattr(
        "kohakuterrarium.computer.android.place.shutil.disk_usage", lambda path: usage
    )
    with pytest.raises(PlaceUnavailableError, match="5 MB are free"):
        await place.open(ALICE)
    assert await place.desks() == []


async def test_googles_programs_get_folders_of_ours_and_no_keys(
    place, android, monkeypatch
):
    monkeypatch.setenv("OPENAI_API_KEY", "secret")
    await ready(place)
    for argv, env in android.started:
        assert "OPENAI_API_KEY" not in env
        assert env["ANDROID_USER_HOME"].startswith(str(place.folder))
        assert env["ANDROID_ADB_SERVER_PORT"] not in ("", "5037")
        assert "-no-window" in argv or "--one-device" in argv
