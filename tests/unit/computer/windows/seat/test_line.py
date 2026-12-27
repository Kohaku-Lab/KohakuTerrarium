"""The line to the program in the seat, with real pipes and processes of Windows."""

import asyncio
import subprocess
import sys

import pytest

if sys.platform != "win32":
    pytest.skip("named pipes of Windows", allow_module_level=True)

import _winapi

from kohakuterrarium.computer.errors import (
    PlaceUnavailableError,
    ScreenError,
    ScreenLostError,
)
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.sound.recording import HandHearing
from kohakuterrarium.computer.windows.seat import line, sessions
from kohakuterrarium.computer.windows.seat.hand.pipe import wait_for_kt

SERVER = """
import sys, threading
from kohakuterrarium.computer.sound.takes import Takes
from kohakuterrarium.computer.windows.seat.hand.__main__ import Server

class Hand:
    def __init__(self, stop):
        self.stop, self.hurried, self.folder = stop, threading.Event(), None
        self.takes = Takes(None)
    def answer(self, request):
        match request["op"]:
            case "folder":
                self.folder = request["path"]
            case "where":
                return {"folder": self.folder}
            case "picture":
                return {"data": bytes(300_000)}
            case "long":
                return {"stopped": self.stop.wait(60)}
            case "view":
                return {"hurried": self.hurried.wait(60)}
            case "bad":
                raise ValueError("not possible")
        return {}
    def let_go(self):
        pass

class Sound:
    def read(self):
        return b"\\1\\0" * 9600
    def close(self):
        pass

Server(sys.argv[1], "code 1", Hand, Sound).run()
"""
CALLER = """
import json, sys
pipe = open(sys.argv[1], "r+b", buffering=0)
pipe.write(json.dumps({"id": 1, "op": "ready"}).encode())
print(pipe.read(1000).decode())
"""


@pytest.fixture
def name(monkeypatch, request):
    name = rf"\\.\pipe\kt-test-{id(request)}"
    monkeypatch.setattr(line, "name_for", lambda session: name)
    server = subprocess.Popen([sys.executable, "-c", SERVER, name])
    yield name
    server.kill()
    server.wait()


async def _open() -> HandConnection:
    for _ in range(1500):
        try:
            hand = HandConnection(await line.SeatLine.open(sessions.own_session()))
            await hand.ask("ready")
            return hand
        except FileNotFoundError:
            await asyncio.sleep(0.02)
    raise AssertionError("the pipe did not come")


async def test_each_line_has_a_hand_of_its_own_and_none_waits_for_another(name):
    one, two = await _open(), await _open()
    await one.ask("folder", path="a")
    await two.ask("folder", path="b")
    assert (await one.ask("where"))["folder"] == "a"
    assert len((await one.ask("picture"))["data"]) == 400_000
    with pytest.raises(ScreenError, match="not possible"):
        await one.ask("bad")

    step = asyncio.create_task(one.ask("long"))
    # what plays is heard while a step is done
    hearing = HandHearing(one)
    assert set(await asyncio.wait_for(hearing.next(), 10)) == {0, 1}
    await hearing.close()
    assert (await two.ask("where"))["folder"] == "b"
    step.cancel()
    # the step that was cancelled ended there, so the next request is answered
    assert (await asyncio.wait_for(one.ask("code"), 10))["code"] == "code 1"

    view = asyncio.create_task(one.ask("view", gives_way=True))
    await asyncio.sleep(0)
    assert (await asyncio.wait_for(one.ask("where"), 10))["folder"] == "a"
    assert (await view)["hurried"] is True
    await one.close()
    await two.close()


async def test_another_kohakuterrarium_waits_until_the_first_has_left(name):
    def call() -> str:
        command = [sys.executable, "-c", CALLER, name]
        return subprocess.run(command, capture_output=True, text=True).stdout

    first = await _open()
    assert "another KohakuTerrarium" in await asyncio.to_thread(call)
    assert (await first.ask("where"))["folder"] is None
    await first.close()
    said = await asyncio.to_thread(call)
    assert '"id": 1' in said and "error" not in said


async def test_quit_ends_it_and_a_program_outside_the_seat_is_not_believed(name):
    hand = await _open()
    with pytest.raises(PlaceUnavailableError, match="outside the second seat"):
        await line.SeatLine.open(sessions.own_session() + 1)
    with pytest.raises(ScreenLostError):
        await hand.ask("quit")
        await hand.ask("where")
    await hand.close()
    # Its process may take a moment to end.
    for _ in range(200):
        try:
            late = await line.SeatLine.open(sessions.own_session())
        except FileNotFoundError:
            return
        late.kill()
        await late.wait()
        await asyncio.sleep(0.05)
    pytest.fail("it still answers")


async def test_a_caller_that_left_before_it_was_heard_does_not_end_the_server():
    name = rf"\\.\pipe\kt-test-left-{id(asyncio.current_task())}"
    listen = _winapi.ConnectNamedPipe

    def left_already(pipe, overlapped):
        open(name, "r+b", buffering=0).close()
        return listen(pipe, overlapped=overlapped)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(_winapi, "ConnectNamedPipe", left_already)
        gone = wait_for_kt(name)
    with pytest.raises((EOFError, OSError)):
        gone.recv_bytes()
    gone.close()
