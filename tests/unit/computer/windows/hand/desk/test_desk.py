"""The windows of a desk behind the user's own, and who has the front."""

import pytest

from kohakuterrarium.computer.windows.hand.desk import desk as module
from tests.helpers.computer.fake_windows import USERS, FakeApi, desk_of


@pytest.fixture
def api():
    api = FakeApi()
    api.open(1, "Bank", (0, 0, 900, 700), USERS)
    api.front_window = 1
    return api


def test_only_programs_of_the_desk_are_there(api):
    api.open(2, "Paint", (150, 80, 400, 300))
    (window,) = desk_of(api).windows()
    # counted from the corner of the desk, not of the monitor
    assert (window.title, window.x, window.y) == ("Paint", 50, 30)


def test_a_new_window_goes_behind_the_users_and_into_the_desk(api):
    api.open(2, "Paint", (2000, -90, 5000, 300))
    desk = desk_of(api)
    desk.windows()
    assert api.order == [1, 2] and api.front_window == 1
    assert api.there[2].box == (100, 50, 1000, 300)
    # where the user moves it later it stays
    api.there[2].box = (300, 200, 400, 300)
    assert desk.windows()[0].x == 200


def test_the_order_is_the_creatures_and_a_dialog_stays_on_its_window(api):
    desk = desk_of(api)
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
    desk = desk_of(api)
    api.open(2, "Paint", (100, 50, 400, 300))
    desk.windows()
    api.there[2].minimised = True
    desk.windows()
    assert not api.there[2].minimised and api.order[-1] == 2


def test_a_window_that_the_user_puts_away_is_gone_from_the_desk(api, monkeypatch):
    desk = desk_of(api)
    desk.take_in(1)
    desk.steps_back(1)
    # Windows minimises it a little later than it is told to
    assert [window.id for window in desk.windows()] == [1]
    api.there[1].minimised = True
    assert [window.id for window in desk.windows()] == [1]
    monkeypatch.setattr(module, "BACK_WITHIN_S", -1)
    assert desk.windows() == [] and desk.is_whole()


def test_a_window_of_the_user_is_drawn_smaller_and_never_moved(api):
    api.open(2, "Paint", (150, 80, 400, 300))
    api.open(5, "Krita", (1000, 0, 2000, 1000), USERS, minimised=True)
    api.open(6, "Brushes", (1500, 100, 200, 100), USERS, owner=5)
    api.open(7, "Program Manager", (0, 0, 9, 9), USERS, furniture=True)
    desk = desk_of(api)
    assert desk.others() == [(5, "Krita"), (1, "Bank")]
    assert [window.id for window in desk.windows()] == [2]

    desk.take_in(5)
    assert desk.others() == [(1, "Bank")]
    paint, krita, brushes = desk.windows()
    assert not paint.users and krita.users and brushes.users
    # half as large, as the desk is 1000 pixels wide
    assert (krita.x, krita.y, krita.width, krita.height) == (0, 0, 1000, 500)
    assert (brushes.x, brushes.y, brushes.width) == (250, 50, 100)
    assert krita.inside(500, 250) == (1000, 500)
    assert api.there[5].box == (1000, 0, 2000, 1000)
    # once the user puts it away, it is away
    api.there[5].minimised = True
    assert 5 not in [window.id for window in desk.windows()]
    assert api.there[5].minimised
