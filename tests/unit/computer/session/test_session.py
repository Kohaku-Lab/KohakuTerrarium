"""One creature at its desk: old points, answers with several lists, shared places."""

import asyncio

import pytest

from kohakuterrarium.computer.desks import remove_desk
from kohakuterrarium.computer.errors import (
    ComputerError,
    PlaceBusyError,
    PlaceUnavailableError,
    ScreenLostError,
)
from kohakuterrarium.computer.places.holds import KEPT_S, Holds
from kohakuterrarium.computer.places.protocol import (
    CAN_SET_UP,
    NOT_HERE,
    READY,
    SETTING_UP,
    Desk,
    PlaceState,
)
from kohakuterrarium.computer.session.session import ComputerSession
from kohakuterrarium.computer.steps import run
from kohakuterrarium.modules.sandbox.services import FolderLimits
from kohakuterrarium.screen import control as control_module
from tests.helpers.fake_computer import FakePlace

CLICK = [{"do": "click", "x": 50, "y": 50}]


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(run, "SETTLE_STILL_MS", 1.0)
    monkeypatch.setattr(control_module, "ASK_EVERY_S", 0.01)


@pytest.fixture
def place():
    return FakePlace()


@pytest.fixture
def session(place):
    session = ComputerSession(place, Desk("s1", "alice"))
    session.round = 1
    return session


async def test_an_old_point_is_refused_where_the_screen_changed(place, session):
    await session.look()
    place.desktop.paint((30, 30, 70, 70), "black")
    done = await session.do(CLICK)
    assert "has changed at (50, 50)" in done.report.stopped
    assert place.desktop.steps == [] and done.report.done == 0
    # the answer brought the new picture, so the same point is good now
    session.round += 1
    assert (await session.do(CLICK)).report.stopped == ""
    assert place.desktop.kinds() == ["click"]


async def test_what_the_screen_says_of_itself_is_told_after_steps_only_when_new(
    place, session
):
    await session.look()
    place.screens[-1].note = "it is slow"
    assert (await session.do(CLICK)).look.note == "it is slow"
    session.round += 1
    assert (await session.do(CLICK)).look.note == ""
    assert (await session.look()).note == "it is slow"


async def test_a_change_elsewhere_does_not_stop_a_click(place, session):
    await session.look()
    place.desktop.paint((200, 200, 399, 299), "black")
    assert (await session.do(CLICK)).report.stopped == ""


async def test_a_place_that_moves_by_itself_may_be_clicked(place, session):
    await session.look()
    colours = iter(["black", "red", "blue", "green"] * 50)
    first = place.screens[0]
    plain = first.picture

    async def moving(region=None, *, pointer=True):
        place.desktop.paint((30, 30, 70, 70), next(colours))
        return await plain(region, pointer=pointer)

    first.picture = moving
    assert (await session.do(CLICK)).report.done == 1


async def test_a_list_without_a_look_before_is_done(place, session):
    assert (await session.do(CLICK)).report.done == 1


async def test_after_a_stop_the_other_lists_of_that_answer_are_not_done(place, session):
    bad = [{"do": "check", "that": {"file": "/none"}, "timeout": 0.01}]
    first, second = await asyncio.gather(
        session.do(bad), session.do(CLICK), return_exceptions=True
    )
    assert first.report.stopped
    assert isinstance(second, ComputerError) and "nothing was done" in str(second)
    assert place.desktop.steps == []
    session.round += 1
    assert (await session.do(CLICK)).report.done == 1


async def test_where_nobody_counts_answers_no_call_is_held_back_for_ever(
    place, session
):
    """An agent outside KT has the tools without its answers being counted."""
    session.round = 0
    bad = [{"do": "check", "that": {"file": "/none"}, "timeout": 0.01}]
    assert (await session.do(bad)).report.stopped
    assert (await session.do(CLICK)).report.done == 1
    session.control.use("click")
    session.control.give_back()
    assert (await session.do(CLICK)).report.stopped
    assert (await session.do(CLICK)).report.done == 1


async def test_a_list_with_a_fault_does_nothing_and_blocks_nothing(place, session):
    with pytest.raises(ComputerError):
        await session.do([*CLICK, {"do": "jump"}])
    assert place.desktop.steps == []
    assert (await session.do(CLICK)).report.done == 1


async def test_the_user_stops_a_list_and_the_next_call_waits(place, session):
    def take(desk, step):
        session.control.take()

    await session.look()
    place.desktop.on["click"] = take
    done = await session.do([*CLICK, {"do": "key", "keys": "a"}])
    assert "the user took over the screen" in done.report.stopped
    assert place.desktop.kinds() == ["click"]
    looking = asyncio.create_task(session.look())
    await asyncio.sleep(0.05)
    assert not looking.done()
    session.control.give_back()
    assert (await asyncio.wait_for(looking, 5)).size == (400, 300)


@pytest.mark.parametrize(
    ("state", "says"),
    [
        (PlaceState(SETTING_UP, "building", "step 3 of 9"), "being set up (step 3"),
        (PlaceState(CAN_SET_UP, "image_missing"), "not set up yet"),
        (PlaceState(NOT_HERE, "docker_missing", "no Docker here"), "no Docker here"),
    ],
)
async def test_a_place_that_is_not_ready_says_why(place, session, state, says):
    place.status = state
    with pytest.raises(PlaceUnavailableError, match="fake.desk") as caught:
        await session.look()
    assert says in str(caught.value)
    assert place.screens == [] and not session.running


@pytest.mark.parametrize(
    "state",
    [PlaceState(READY, "image_older"), PlaceState(SETTING_UP, "building", usable=True)],
)
async def test_a_place_that_gets_something_newer_works_on(place, session, state):
    place.status = state
    assert (await session.look()).size == (400, 300)


async def test_a_creature_hears_that_the_user_deleted_its_desktop(place, session):
    await session.look()
    place.desktop.lost = True
    await remove_desk(place, place.desk_id(session.desk))
    with pytest.raises(ScreenLostError, match="deleted this desktop"):
        await session.look()
    assert (await session.look()).size == (400, 300)


async def test_a_lost_desktop_is_opened_again_at_the_next_call(place, session):
    await session.look()
    place.desktop.lost = True
    assert not session.running
    with pytest.raises(ScreenLostError, match="without the programs that were open"):
        await session.look()
    assert len(place.screens) == 1
    assert (await session.look()).size == (400, 300)
    assert [screen.closed for screen in place.screens] == [True, False]


async def test_a_click_meant_for_the_lost_desktop_is_not_done_on_the_new_one(
    place, session
):
    await session.look()
    place.desktop.paint((0, 0, 200, 200), "red")
    await session.look()
    place.desktop.lost = True
    # the user starts it again in the panel; the creature has not heard of the loss
    await session.viewer()
    assert session.running
    session.round += 1
    done = await session.do([{"do": "click", "x": 100, "y": 100}])
    assert "has changed at (100, 100)" in done.report.stopped
    assert place.desktop.steps == []


async def test_stopping_keeps_the_desk_and_starting_over_does_not(place, session):
    await session.look()
    before = place.desktop
    await session.stop()
    assert (place.running, session.running) == (set(), False)
    await session.look()
    assert place.desktop is before
    await session.start_over()
    await session.look()
    assert place.desktop is not before


async def test_a_shared_place_names_who_has_it():
    now = [0.0]
    holds, place = Holds(lambda: now[0]), FakePlace("windows.background", shared=True)
    alice = ComputerSession(place, Desk("s1", "alice"), holds)
    bob = ComputerSession(place, Desk("s1", "bob"), holds)
    await alice.look()
    now[0] = 120
    await alice.look()
    now[0] = 150
    with pytest.raises(PlaceBusyError) as caught:
        await bob.look()
    assert "in use by alice for 2 min, last 30 s ago" in str(caught.value)
    # it is free once alice left it alone, or stopped
    now[0] = 120 + KEPT_S
    await bob.look()
    with pytest.raises(PlaceBusyError, match="bob"):
        await alice.look()
    await bob.stop()
    await alice.look()


async def test_a_shared_place_that_cannot_open_is_not_kept():
    holds, place = Holds(), FakePlace("android", shared=True)
    place.status = PlaceState(NOT_HERE, "no_phone", "no phone is connected")
    alice = ComputerSession(place, Desk("s1", "alice"), holds)
    bob = ComputerSession(place, Desk("s1", "bob"), holds)
    for session in (alice, bob):
        with pytest.raises(PlaceUnavailableError, match="no phone"):
            await session.look()


async def test_a_long_list_keeps_a_shared_place():
    now = [0.0]
    holds, place = Holds(lambda: now[0]), FakePlace("android", shared=True)
    alice = ComputerSession(place, Desk("s1", "alice"), holds)
    bob = ComputerSession(place, Desk("s1", "bob"), holds)
    await alice.look()
    started, finish = asyncio.Event(), asyncio.Event()

    async def long(desk, step):
        started.set()
        await finish.wait()

    place.desktop.on["click"] = long
    working = asyncio.create_task(alice.do(CLICK))
    await asyncio.wait_for(started.wait(), 5)
    now[0] = KEPT_S * 3
    with pytest.raises(PlaceBusyError, match="alice for 15 min, and at work now"):
        await bob.look()
    finish.set()
    await working
    # the time without use counts from the end of the work
    with pytest.raises(PlaceBusyError, match="last 0 s ago"):
        await bob.look()


async def test_a_window_is_shown_by_a_part_of_its_title(place, session):
    await session.look()
    place.desktop.open_window("Krita - painting", (-20, 10, 120, 80))
    look = await session.look(window="krita")
    assert look.region == (0, 10, 100, 80)
    with pytest.raises(ComputerError, match="open windows: Krita - painting"):
        await session.look(window="gimp")


async def test_the_desk_starts_again_when_its_programs_may_reach_something_else(
    place, session
):
    await session.look()
    session.limits = FolderLimits(rules="other rules for programs of this computer")
    assert "started again" not in (await session.look()).note
    session.limits = FolderLimits(network=False)
    session.round += 1
    assert "started again" in (await session.look()).note
    assert not place.opened[-1].online
    session.round += 1
    assert "started again" not in (await session.look()).note
