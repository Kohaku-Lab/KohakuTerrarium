"""The ADB server of our own, and commands for a phone."""

import asyncio
import socket

import pytest

from kohakuterrarium.computer.android.phone import adb, running
from kohakuterrarium.computer.android.phone.adb import (
    AdbServer,
    Phone,
    free_port,
    usable,
)
from kohakuterrarium.computer.errors import ScreenError, ScreenLostError


@pytest.fixture
def server(android, tmp_path):
    return AdbServer(lambda: tmp_path / "adb", tmp_path / "a" / "port", dict)


async def test_it_starts_once_and_takes_no_real_phone(server, android):
    first, second = await asyncio.gather(server.start(), server.start())
    assert first == second == server.port != 5037
    ((argv, env),) = android.started
    assert "--one-device" in argv
    assert env["ADB_MDNS_AUTO_CONNECT"] == "none"
    assert int(env["ADB_LOCAL_TRANSPORT_MAX_PORT"]) < 5555
    assert env["ANDROID_ADB_SERVER_PORT"] == str(first)


async def test_a_later_run_uses_the_server_that_is_there(server, android, tmp_path):
    port = await server.start()
    later = AdbServer(lambda: tmp_path / "adb", tmp_path / "a" / "port", dict)
    assert await later.start() == port and len(android.started) == 1
    await later.rest()
    assert not android.adb_runs
    # what the first one knew is no longer true
    await server.start()
    assert len(android.started) == 2 and android.adb_runs


async def test_a_server_that_ends_at_once_is_a_fault(server, android, monkeypatch):
    async def dead(argv, env, log=None):
        return type("Dead", (), {"alive": False})()

    monkeypatch.setattr(adb.Program, "start", dead)
    with pytest.raises(ScreenError, match="did not start"):
        await server.start()


async def test_a_phone_that_is_not_there_is_lost(server):
    with pytest.raises(ScreenLostError, match="device not found"):
        await Phone(server, "emulator-1").output("true")


async def test_a_command_without_an_end(server, android):
    await server.start()
    phone = Phone(server, f"emulator-{running.PORTS.start}")
    await android._start_phone("one", running.PORTS.start)
    android.phone.scripts = {"endless": (-1, "begin")}
    command = "timeout -s KILL 9 sh -c endless"
    with pytest.raises(ScreenError, match="longer than 0.1 s"):
        await phone.shell(command, 0.1)
    said = await phone.shell(command, 0.1, partly=True)
    assert (said.code, said.text) == (None, "begin")


async def test_a_file_arrives_whole(server, android, tmp_path):
    await server.start()
    await android._start_phone("one", running.PORTS.start)
    data = bytes(range(256)) * 1000
    (tmp_path / "file").write_bytes(data)
    await Phone(server, f"emulator-{running.PORTS.start}").send_file(
        tmp_path / "file", "/data/x"
    )
    assert android.phone.files["/data/x"] == data


def test_a_used_port_is_not_usable():
    port = free_port()
    assert usable(port)
    with socket.socket() as other:
        other.bind(("127.0.0.1", port))
        other.listen()
        assert not usable(port)
