"""The windows of a desk behind the user's own, and who has the front."""

import pytest

from kohakuterrarium.computer.windows.hand.desk import FrontGuard, OwnDesk
from tests.helpers.fake_windows import USERS, FakeApi


@pytest.fixture
def api():
    api = FakeApi()
    api.open(1, "Bank", (0, 0, 900, 700), USERS)
    api.front_window = 1
    return api


def test_only_programs_of_the_desk_are_there(api):
    api.open(2, "Paint", (150, 80, 400, 300))
    (window,) = OwnDesk(api).windows()
    # counted from the corner of the desk, not of the monitor
    assert (window.title, window.x, window.y) == ("Paint", 50, 30)


def test_a_new_window_goes_behind_the_users_and_into_the_desk(api):
    api.open(2, "Paint", (2000, -90, 5000, 300))
    desk = OwnDesk(api)
    desk.windows()
    assert api.order == [1, 2] and api.front_window == 1
    assert api.there[2].box == (100, 50, 1000, 300)
    # where the user moves it later it stays
    api.there[2].box = (300, 200, 400, 300)
    assert desk.windows()[0].x == 200


def test_the_order_is_the_creatures_and_a_dialog_stays_on_its_window(api):
    desk = OwnDesk(api)
    api.open(2, "Paint", (100, 50, 400, 300))
    api.open(3, "Notes", (100, 50, 400, 300))
    assert [w.id for w in desk.windows()] == [2, 3]
    api.open(4, "Save as", (120, 70, 200, 100), owner=2)
    desk.windows()
    desk.raise_up(3)
    assert [w.id for w in desk.windows()] == [2, 4, 3]
    desk.raise_up(2)
    assert [w.id for w in desk.windows()] == [3, 2, 4]
    api.close(4)
    assert [w.id for w in desk.windows()] == [3, 2]


def test_a_minimised_window_can_be_seen_again(api):
    desk = OwnDesk(api)
    api.open(2, "Paint", (100, 50, 400, 300))
    desk.windows()
    api.there[2].minimised = True
    desk.windows()
    assert not api.there[2].minimised and api.order[-1] == 2


def test_the_front_goes_back_to_the_user_unless_they_took_it(api):
    guard = FrontGuard(api)
    api.open(2, "Paint", (100, 50, 400, 300))
    api.front_window = 2
    assert guard.look() and api.front_window == 1
    # a click of the user on the window is their own wish
    api.front_window, api.idle = 2, 20
    assert not guard.look() and api.front_window == 2


def test_the_front_that_is_given_back_is_the_users_latest(api):
    guard = FrontGuard(api)
    api.open(5, "Mail", (0, 0, 10, 10), USERS)
    api.front_window = 5
    assert not guard.look()
    api.open(2, "Paint", (100, 50, 400, 300))
    api.front_window = 2
    assert guard.look() and api.front_window == 5
