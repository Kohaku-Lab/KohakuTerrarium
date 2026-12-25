"""Starting phones, finding those that run, and putting them to sleep."""

import asyncio

import pytest

from kohakuterrarium.computer.android.phone import running
from kohakuterrarium.computer.android.phone.adb import AdbServer
from kohakuterrarium.computer.android.phone.running import Starter
from kohakuterrarium.computer.errors import PlaceUnavailableError, ScreenLostError
from tests.helpers.computer.fake_android import FakePhone


@pytest.fixture
def starter(android, tmp_path):
    server = AdbServer(lambda: tmp_path / "adb", tmp_path / "port", dict)
    android.folder.mkdir(parents=True)
    return Starter(lambda: tmp_path / "emulator", server, android.folder, dict)


async def test_two_started_at_once_get_ports_of_their_own(starter, android):
    one, two = await asyncio.gather(
        starter.start("one", "host"), starter.start("two", "host")
    )
    assert one.console != two.console and {one.console, two.console} <= set(
        running.PORTS
    )
    assert await starter.names() == {"one": one.console, "two": two.console}
    assert await one.alive()
    await one.sleep()
    assert not await one.alive() and await two.alive()
    assert "one" in android.asleep


async def test_it_starts_without_a_window_or_a_sound(starter, android):
    await starter.start("one", "host")
    argv, _ = android.started[-1]
    assert {"-no-window", "-no-audio"} <= set(argv)


async def test_a_phone_is_up_when_its_storage_is_there(starter, android):
    android.asleep["one"] = FakePhone("one", mounting=3)
    await starter.start("one", "host")
    assert android.phone.mounting == 0


async def test_only_the_phone_of_that_name_is_found(starter):
    assert await starter.find("one") is None
    started = await starter.start("one", "host")
    assert await starter.find("two") is None
    found = await starter.find("one")
    assert found.console == started.console
    now = asyncio.get_running_loop().time
    began = now()
    await found.sleep()
    # Its ports are not usable for a while on Linux and macOS, though it has ended.
    assert now() - began < running.SLEEP_S / 2
    assert await starter.find("one") is None


async def test_a_phone_of_another_kohakuterrarium_is_left_alone(
    starter, android, tmp_path
):
    phone = await starter.start("one", "host")
    server = AdbServer(lambda: tmp_path / "adb", tmp_path / "other", dict)
    other = Starter(lambda: tmp_path / "emulator", server, tmp_path, dict)
    assert await other.names() == {} and await other.find("one") is None
    assert await phone.alive()


async def test_a_phone_that_gives_no_answer_is_not_started_twice(
    starter, android, monkeypatch
):
    await starter.start("one", "host")
    monkeypatch.setattr(running, "FIND_S", 0.1)
    android.phone.shell = lambda command: (0, "")
    with pytest.raises(ScreenLostError, match="gives no answer"):
        await starter.find("one")


async def test_a_start_that_takes_too_long_is_ended(starter, android, monkeypatch):
    monkeypatch.setattr(running, "START_S", 0.1)
    monkeypatch.setattr(running, "BOOTED", "getprop nothing")
    with pytest.raises(PlaceUnavailableError, match="within 0.1 s"):
        await starter.start("one", "host")
    assert not android.phones


async def test_a_phone_is_saved_with_its_screen_off_and_wakes_with_it_on(
    starter, android
):
    phone = await starter.start("one", "host")
    assert android.phone.lit
    await phone.sleep()
    assert not android.asleep["one"].lit
    await starter.start("one", "host")
    assert android.phone.lit


async def test_a_phone_that_does_not_fall_asleep_is_killed(
    starter, android, monkeypatch
):
    phone = await starter.start("one", "host")

    async def deaf(port, *commands):
        raise OSError("no answer")

    async def goes_on(seconds):
        return False

    monkeypatch.setattr(running, "_console", deaf)
    monkeypatch.setattr(running, "SLEEP_S", 0.05)
    monkeypatch.setattr(phone._program, "ended", goes_on)
    await phone.sleep()
    assert not phone._program.alive


async def test_without_a_free_port_no_phone_starts(starter, monkeypatch):
    monkeypatch.setattr(running, "usable", lambda port: False)
    monkeypatch.setattr(running, "PORTS", range(5586, 5590, 2))
    with pytest.raises(PlaceUnavailableError, match="too many"):
        await starter.start("one", "host")
