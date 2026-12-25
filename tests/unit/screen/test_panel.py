"""The user's panel: it shows, starts nothing unasked, and never disturbs a list."""

import asyncio
import io
from contextlib import asynccontextmanager

import pytest
from PIL import Image

from kohakuterrarium.computer.errors import ScreenLostError, StepUnsureError
from kohakuterrarium.computer.places.protocol import CAN_SET_UP, Desk, PlaceState
from kohakuterrarium.screen import control, panel
from kohakuterrarium.screen.panel import Panel
from kohakuterrarium.screen.source import Glance
from kohakuterrarium.computer.session.session import ComputerSession
from kohakuterrarium.computer.shared import watch
from tests.helpers.computer.fake_computer import FakePlace, FakeScreen


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(panel, "TELL_EVERY_S", 0.01)
    monkeypatch.setattr(panel, "UNPACED_EVERY_S", 0.01)
    monkeypatch.setattr(panel, "SETTLED_S", 0.05)
    monkeypatch.setattr(watch, "LOOK_EVERY_S", 0.01)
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


async def test_it_says_when_the_pictures_come_a_slower_way(place, session):
    await session.look()
    async with opened(session) as client:
        await client.until(state(slow=False))
        place.desktop.slow = True
        await client.until(state(slow=True))


async def test_a_slow_screen_neither_holds_the_pictures_nor_runs_behind_the_wheel(
    place, session, monkeypatch
):
    going, began = asyncio.Event(), asyncio.Event()
    await session.look()
    perform = FakeScreen.perform

    async def slow(screen, step):
        began.set()
        await going.wait()
        return await perform(screen, step)

    monkeypatch.setattr(FakeScreen, "perform", slow)
    wheel = {"do": "scroll", "x": 10, "y": 10}
    async with opened(session) as client:
        client.say(type="view", fit=None)
        await client.until(lambda frame: frame["type"] == "frame")
        client.say(type="shown")
        client.say(type="input", step={**wheel, "dy": 1})
        await asyncio.wait_for(began.wait(), 5)
        for y in (12, 14, 16):
            client.say(type="input", step={"do": "move", "x": 10, "y": y})
            client.say(type="input", step={**wheel, "y": y, "dy": 2})
        client.say(type="input", step={**wheel, "y": 200, "dy": -1})
        for left in range(0, 80, 10):
            shown = client.pictures()
            place.desktop.paint((left, 0, left + 9, 99), "black")
            async with asyncio.timeout(5):
                while client.pictures() == shown:
                    await asyncio.sleep(0.005)
            client.say(type="shown")
        going.set()
        async with asyncio.timeout(5):
            while len(place.desktop.steps) < 3:
                await asyncio.sleep(0.005)
    assert [(step["y"], step["dy"]) for step in place.desktop.steps] == [
        *((10, 1), (16, 6), (200, -1))
    ]


async def test_a_slow_line_gets_the_newest_picture_and_never_a_row_of_old_ones(
    place, session
):
    await session.look()
    async with opened(session) as client:
        client.say(type="view", fit=[200, 200])
        for left in range(0, 200, 10):
            place.desktop.paint((left, 0, left + 9, 99), "black")
            await asyncio.sleep(0.01)
        # nobody has shown a picture yet
        assert client.pictures() <= panel.AHEAD + 1
        seen = client.pictures()
        client.say(type="shown")
        async with asyncio.timeout(5):
            while client.pictures() == seen:
                await asyncio.sleep(0.005)
        newest = Image.open(io.BytesIO(client.frames[-1]["jpeg"]))
        assert newest.size == (200, 150)
        assert newest.convert("L").getpixel((97, 20)) < 40


async def test_a_screen_that_comes_to_rest_is_shown_sharp(place, session):
    await session.look()
    async with opened(session) as client:
        client.say(type="view", fit=None)
        viewer = place.screens[0]
        async with asyncio.timeout(5):
            while len(place.screens) < 2 or not place.screens[1].asked:
                client.say(type="shown")
                await asyncio.sleep(0.005)
            viewer = place.screens[1]
            for left in range(0, 300, 20):
                place.desktop.paint((left, 0, left + 9, 99), "red")
                client.say(type="shown")
                await asyncio.sleep(0.01)
            assert panel.MOVING_QUALITY in [quality for _, quality in viewer.asked]
            while viewer.asked[-1][1] == panel.MOVING_QUALITY:
                client.say(type="shown")
                await asyncio.sleep(0.005)
        seen = client.pictures()
        client.say(type="shown")
        await asyncio.sleep(0.2)
        assert client.pictures() == seen


async def test_a_quiet_screen_is_used_at_once_and_the_creature_hears_of_it(
    place, session, monkeypatch
):
    monkeypatch.setattr(control, "QUIET_AFTER_S", 0.2)
    move, click = {"do": "move", "x": 5, "y": 6}, {"do": "click", "x": 5, "y": 6}
    async with opened(session) as client:
        client.say(type="start")
        await client.until(state(running=True))
        # the pointer on its way over the picture is nothing the creature waits for
        client.say(type="input", step=move)
        client.say(type="input", step={"do": "click", "x": 9999, "y": 1})
        client.say(type="input", step={"do": "run", "code": "rm -rf ~"})
        assert session.control.holder == control.CREATURE
        client.say(type="input", step=click)
        await client.until(state(holder="user", in_passing=True))
        assert place.desktop.steps == [move, click]
        # the pointer that still lies on the picture does not hold it any longer
        for _ in range(8):
            client.say(type="input", step=move)
            await asyncio.sleep(0.05)
        assert session.control.holder == control.CREATURE
        async with asyncio.timeout(5):
            assert "has worked on this screen" in (await session.look()).note
            assert (await session.look()).note == ""


async def test_a_running_list_is_ended_by_taking_over_and_by_no_stray_click(
    place, session
):
    going, stray = asyncio.Event(), {"do": "click", "x": 7, "y": 7}

    async def key(desktop, step):
        await going.wait()

    async with opened(session) as client:
        client.say(type="start")
        await client.until(state(running=True, doing=False))
        place.desktop.on["key"] = key
        keys = [{"do": "key", "keys": "a"}, {"do": "key", "keys": "b"}]
        working = asyncio.create_task(session.do(keys))
        await client.until(state(doing=True, holder="creature"))
        client.say(type="input", step=stray)
        client.say(type="take")
        await client.until(state(holder="user", in_passing=False))
        client.say(type="input", step=stray)
        going.set()
        done = await asyncio.wait_for(working, 5)
        assert "took over" in done.report.stopped
        assert [step["do"] for step in place.desktop.steps].count("key") == 1
        await client.until(state(doing=False))
        client.say(type="give_back")
        await client.until(state(holder="creature"))
        assert place.desktop.steps.count(stray) == 1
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


def missed(client) -> list[bool]:
    return [frame["sent"] for frame in client.frames if frame["type"] == "missed"]


async def test_an_input_waits_for_a_connection_that_comes_back(session, place):
    await session.look()
    async with opened(session) as client:
        client.say(type="take")
        await client.until(state(holder="user"))
        place.desktop.away.set()
        client.say(type="input", step={"do": "click", "x": 1, "y": 2})
        await asyncio.sleep(0.05)
        assert place.desktop.steps == []
        place.desktop.away.clear()
        async with asyncio.timeout(5):
            while not place.desktop.steps:
                await asyncio.sleep(0.005)
        assert missed(client) == []


async def test_inputs_that_waited_in_vain_are_told_and_never_sent_late(
    session, place, monkeypatch
):
    monkeypatch.setattr(panel, "HOLD_S", 0.05)
    await session.look()
    async with opened(session) as client:
        client.say(type="take")
        await client.until(state(holder="user"))
        place.desktop.away.set()
        for x in (1, 2, 3):
            client.say(type="input", step={"do": "click", "x": x, "y": 2})
        async with asyncio.timeout(5):
            while len(missed(client)) < 3:
                await asyncio.sleep(0.005)
        place.desktop.away.clear()
        client.say(type="input", step={"do": "click", "x": 4, "y": 2})
        async with asyncio.timeout(5):
            while not place.desktop.steps:
                await asyncio.sleep(0.005)
        await asyncio.sleep(0.05)
    assert [step["x"] for step in place.desktop.steps] == [4]
    assert missed(client) == [False] * 3


async def test_an_input_nobody_knows_about_is_told_as_that(session, place):
    def cut(desktop, step):
        raise StepUnsureError("the connection broke off")

    await session.look()
    async with opened(session) as client:
        client.say(type="take")
        place.desktop.on["key"] = cut
        client.say(type="input", step={"do": "key", "keys": "a"})
        await client.until(lambda frame: frame["type"] == "missed")
    assert missed(client) == [True]


async def test_a_button_the_user_left_pressed_is_let_go_before_the_creature_goes_on(
    session, place, monkeypatch
):
    monkeypatch.setattr(control, "OFFER_AFTER_S", 0.1)
    monkeypatch.setattr(control, "RETURN_AFTER_S", 0.4)
    let_go_before = []
    await session.look()
    place.desktop.on["click"] = lambda desktop, _: let_go_before.append(
        desktop.let_go > 0
    )
    async with opened(session) as client:
        client.say(type="take")
        await client.until(state(holder="user"))
        client.say(type="input", step={"do": "down", "x": 1, "y": 2})
        click = [{"do": "click", "x": 5, "y": 5}]
        async with asyncio.timeout(5):
            # the list that waited is not done, one of the next answer is
            await session.do(click)
            session.round += 1
            await session.do(click)
    assert place.desktop.kinds() == ["down", "click"]
    assert let_go_before == [True]


async def test_a_card_gets_no_picture_while_what_it_shows_is_private(
    place, session, monkeypatch
):
    now = Glance(title="Bank", private=True)

    async def glance():
        return now

    monkeypatch.setattr(session, "glance", glance)
    await session.look()
    async with opened(session) as client:
        client.say(type="view", fit=None, card=True)
        await client.until(state(private=True, title="Bank"))
        client.frames.clear()
        place.desktop.paint((0, 0, 99, 99), "black")
        await asyncio.sleep(0.05)
        assert client.pictures() == 0
        now = Glance(title="Mail")
        await client.until(state(private=False, title="Mail"))
        await client.until(lambda frame: frame["type"] == "frame")


def _is_sound(frame) -> bool:
    return frame["type"] == "sound"


async def test_a_desk_is_heard_only_while_the_user_wants_it(place, session):
    await session.look()
    played = 0

    def plays(seconds):
        nonlocal played
        played += 1
        return b"\1\0" * 100

    async def later(pieces):
        """Until so many pieces more have played there."""
        end = played + pieces
        async with asyncio.timeout(10):
            while played < end:
                await asyncio.sleep(0.005)

    place.desktop.plays = plays
    async with opened(session) as client:
        assert (await client.until(state(running=True)))["deaf"] == ""
        await asyncio.sleep(0.05)
        assert not any(map(_is_sound, client.frames)) and not place.desktop.heard_by
        client.say(type="sound", on=True)
        assert (await client.until(_is_sound))["pcm"] == b"\1\0" * 100
        # one who does not say that it arrived gets no heap of late sound
        await later(panel.SOUND_AHEAD + 5)
        there = sum(map(_is_sound, client.frames))
        assert there == panel.SOUND_AHEAD
        client.say(type="heard")
        await later(5)
        assert sum(map(_is_sound, client.frames)) == there + 1
        client.say(type="sound", on=False)
        async with asyncio.timeout(5):
            while place.desktop.heard_by:
                await asyncio.sleep(0.005)


async def test_silence_is_not_sent_and_a_new_connection_is_heard_too(place, session):
    await session.look()
    place.desktop.plays = lambda seconds: bytes(100)
    async with opened(session) as client:
        client.say(type="sound", on=True)
        await asyncio.sleep(0.05)
        assert not any(map(_is_sound, client.frames))
        place.desktop.lost = True
        with pytest.raises(ScreenLostError):
            await session.look()
        await session.look()
        place.desktop.plays = lambda seconds: b"\1\0" * 100
        await client.until(_is_sound)
        assert not [frame for frame in client.frames if frame["type"] == "muted"]


async def test_a_desk_that_cannot_be_heard_says_why_once(place, session):
    await session.look()
    async with opened(session) as client:
        client.say(type="sound", on=True)
        muted = await client.until(lambda frame: frame["type"] == "muted")
        assert "no sound" in muted["error"]
        await asyncio.sleep(0.05)
        assert sum(frame["type"] == "muted" for frame in client.frames) == 1
        # the pictures go on
        place.desktop.paint((0, 0, 50, 50), "blue")
        shown = client.pictures()
        client.say(type="shown")
        await client.until(lambda _: client.pictures() > shown)
