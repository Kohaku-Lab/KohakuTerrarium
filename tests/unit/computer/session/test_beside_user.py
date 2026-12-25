"""A creature on the desktop of the user: their windows, and waiting while they work."""

import asyncio

import pytest

from kohakuterrarium.computer.places.protocol import AtWork, Desk
from kohakuterrarium.computer.session.session import ComputerSession
from kohakuterrarium.computer.steps import beside, run
from kohakuterrarium.computer.steps.beside import Tell
from tests.helpers.computer.fake_computer import FakeDesktop, FakePlace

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


async def test_a_window_of_the_user_is_there_when_it_is_asked_for(
    session, desktop, said, tell
):
    desktop.open_window("Notes")
    look = await session.look()
    assert look.others == ["Heart - Krita"]
    assert [window.title for window in look.windows] == ["Notes"]

    look = await session.look(window="krita")
    assert look.others == [] and look.windows[-1].users
    assert session.at_work == AtWork("Heart - Krita", users=True)
    done = await session.do([CLICK, CLICK], tell=tell)
    assert done.report.done == 2
    # told once, as both clicks were in the same window
    assert said == [AtWork("Heart - Krita", users=True)]


async def test_a_step_waits_until_the_user_has_stopped_and_is_done_once(
    session, desktop, said, tell
):
    await session.look(window="krita")
    desktop.user_in = "Heart - Krita"
    call = asyncio.create_task(session.do([CLICK, CLICK], tell=tell))
    await asyncio.sleep(0.05)
    assert not call.done() and desktop.steps == []
    assert said == [("you are working in Heart - Krita", "Heart - Krita")]
    desktop.user_in = ""
    report = (await call).report
    assert report.stopped == "" and desktop.kinds() == ["click", "click"]
    assert said[1:] == [("", ""), AtWork("Heart - Krita", users=True)]
    assert report.notes == ["waited 0 s, as the user was working in Heart - Krita"]


async def test_a_call_that_is_stopped_while_it_waits_does_nothing(
    session, desktop, said, tell
):
    await session.look()
    desktop.user_in = "Notes"
    call = asyncio.create_task(session.do([CLICK], tell=tell))
    await asyncio.sleep(0.05)
    call.cancel()
    with pytest.raises(asyncio.CancelledError):
        await call
    desktop.user_in = ""
    await asyncio.sleep(0.03)
    assert desktop.steps == [] and said == [
        ("you are working in Notes", "Notes"),
        ("", ""),
    ]


async def test_on_a_desktop_of_its_own_nothing_is_told_of_a_user():
    session = ComputerSession(FakePlace(), Desk("s1", "alice"))
    look = await session.look()
    assert look.others == [] and session.at_work is None
