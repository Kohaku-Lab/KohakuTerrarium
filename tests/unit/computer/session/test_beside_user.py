"""A creature on the desktop of the user: their windows, and waiting while they work."""

import asyncio

import pytest

from kohakuterrarium.computer.places.protocol import AtWork, Desk
from kohakuterrarium.computer.session.session import ComputerSession
from kohakuterrarium.computer.steps import beside, run
from kohakuterrarium.computer.steps.beside import Tell
from tests.helpers.computer.fake_computer import FakeDesktop, FakePlace
from tests.helpers.waiting import wait_until

CLICK = {"do": "click", "x": 50, "y": 50}


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(run, "SETTLE_STILL_MS", 1.0)
    monkeypatch.setattr(beside, "ASK_EVERY_S", 0.01)


@pytest.fixture
def place():
    return FakePlace(with_user=True)


@pytest.fixture
def desktop(place):
    desk = Desk("s1", "alice")
    place.desktops[place.desk_id(desk)] = desktop = FakeDesktop(
        others=["Heart - Krita"]
    )
    return desktop


@pytest.fixture
def session(place, desktop):
    return ComputerSession(place, Desk("s1", "alice"))


@pytest.fixture
def said():
    return []


@pytest.fixture
def tell(said):
    return Tell(lambda about, window: said.append((about, window)), said.append)


async def test_a_step_waits_until_the_user_has_stopped_and_is_done_once(
    session, desktop, said, tell
):
    await session.look(window="krita")
    desktop.user_in = "Heart - Krita"
    call = asyncio.create_task(session.do([CLICK, CLICK], tell=tell))
    await wait_until(lambda: said)
    assert not call.done() and desktop.steps == []
    assert said == [("you are working in Heart - Krita", "Heart - Krita")]
    desktop.user_in = ""
    report = (await call).report
    assert report.stopped == "" and desktop.kinds() == ["click", "click"]
    assert said[1:] == [("", ""), AtWork("Heart - Krita", users=True)]
    assert report.notes == ["waited 0 s, as the user was working in Heart - Krita"]
