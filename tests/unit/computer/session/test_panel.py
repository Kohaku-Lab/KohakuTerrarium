"""The user's panel: it shows, starts nothing unasked, and gives input only in control."""

import asyncio
from contextlib import asynccontextmanager

import pytest

from kohakuterrarium.computer.places.protocol import CAN_SET_UP, Desk, PlaceState
from kohakuterrarium.computer.session import control, panel
from kohakuterrarium.computer.session.panel import Panel
from kohakuterrarium.computer.session.session import ComputerSession
from tests.helpers.fake_computer import FakePlace


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(panel, "WATCH_EVERY_S", 0.01)
    monkeypatch.setattr(panel, "WORK_EVERY_S", 0.01)
    monkeypatch.setattr(control, "LEFT_AFTER_S", 0)


@pytest.fixture
def place():
    return FakePlace()


@pytest.fixture
def session(place):
    return ComputerSession(place, Desk("s1", "alice"))


class Client:
    def __init__(self) -> None:
        self.frames: list[dict] = []
        self.inbox: asyncio.Queue = asyncio.Queue()

    async def send(self, frame: dict) -> None:
        self.frames.append(frame)

    def say(self, **message) -> None:
        self.inbox.put_nowait(message)

    async def until(self, test) -> dict:
        async with asyncio.timeout(5):
            while True:
                for frame in reversed(self.frames):
                    if test(frame):
                        return frame
                await asyncio.sleep(0.005)

    def pictures(self) -> int:
        return sum(frame["type"] == "frame" for frame in self.frames)


@asynccontextmanager
async def opened(session):
    client = Client()
    task = asyncio.create_task(
        Panel(session, client.send, client.inbox.get).run(), name="panel"
    )
    try:
        yield client
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def state(**wanted):
    return lambda frame: frame["type"] == "state" and wanted.items() <= frame.items()


async def test_opening_the_panel_starts_no_computer(place, session):
    async with opened(session) as client:
        await client.until(state(running=False))
        await asyncio.sleep(0.05)
    assert place.screens == [] and client.pictures() == 0


async def test_it_shows_the_screen_and_only_what_changed(place, session):
    await session.look()
    async with opened(session) as client:
        await client.until(lambda frame: frame["type"] == "frame")
        await asyncio.sleep(0.05)
        assert client.pictures() == 1
        place.desktop.paint((0, 0, 99, 99), "black")
        async with asyncio.timeout(5):
            while client.pictures() < 2:
                await asyncio.sleep(0.005)
    # its own connection is closed, the creature's is not
    assert [screen.closed for screen in place.screens] == [False, True]


async def test_input_counts_only_while_the_user_has_control(place, session):
    move = {"do": "move", "x": 5, "y": 6}
    async with opened(session) as client:
        client.say(type="input", step=move)
        client.say(type="take")
        await client.until(state(holder="user", running=True))
        client.say(type="input", step=move)
        client.say(type="input", step={"do": "click", "x": 9999, "y": 1})
        client.say(type="input", step={"do": "run", "code": "rm -rf ~"})
        client.say(type="give_back")
        await client.until(state(holder="creature", running=True))
        assert place.desktop.steps == [move]
        assert place.desktop.let_go == 1


async def test_a_panel_that_goes_away_gives_the_screen_back(session):
    async with opened(session) as client:
        client.say(type="take")
        await client.until(state(holder="user"))
    assert session.control.holder == "creature"


async def test_a_place_that_cannot_start_is_said_and_the_panel_stays(place, session):
    place.status = PlaceState(CAN_SET_UP, "image_missing")
    async with opened(session) as client:
        client.say(type="take")
        frame = await client.until(lambda frame: "error" in frame)
        assert "not set up yet" in frame["error"]
        assert frame["holder"] == "creature"
        place.status = PlaceState("ready")
        client.say(type="start")
        await client.until(state(running=True))


async def test_a_lost_desktop_stays_off_until_somebody_starts_it(place, session):
    await session.look()
    async with opened(session) as client:
        client.say(type="take")
        await client.until(state(holder="user"))
        await client.until(lambda frame: frame["type"] == "frame")
        connections = len(place.screens)
        place.desktop.lost = True
        await client.until(state(running=False, holder="user"))
        client.say(type="input", step={"do": "move", "x": 5, "y": 5})
        await asyncio.sleep(0.05)
        assert len(place.screens) == connections
        seen = client.pictures()
        client.say(type="start")
        await client.until(state(running=True))
        async with asyncio.timeout(5):
            while client.pictures() == seen:
                await asyncio.sleep(0.005)


async def test_a_turned_screen_is_shown_in_its_new_size(session, place):
    await session.look()
    async with opened(session) as client:
        await client.until(state(size=[400, 300]))
        place.desktop.image = place.desktop.image.rotate(90, expand=True)
        await client.until(state(size=[300, 400]))


async def test_closing_a_second_panel_takes_nothing_from_the_first(session, place):
    await session.look()
    async with opened(session) as computer:
        computer.say(type="take")
        await computer.until(state(holder="user"))
        async with opened(session) as phone:
            await phone.until(state(holder="user"))
        assert session.control.holder == control.USER
    assert session.control.holder == control.CREATURE
