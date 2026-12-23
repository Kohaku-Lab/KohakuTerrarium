"""The end of a desk: programs close, unsaved work does not get lost."""

import pytest

from kohakuterrarium.computer.windows.hand import leaving
from kohakuterrarium.computer.windows.hand.desk import WindowsDesk
from tests.helpers.fake_windows import OURS, USERS, FakeApi


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(leaving, "CLOSE_S", 0.05)
    monkeypatch.setattr(leaving, "ASK_EVERY_S", 0.01)
    api = FakeApi()
    api.open(1, "Krita", (0, 0, 900, 700), USERS)
    api.open(2, "Paint", (0, 0, 400, 300))
    return api


def test_its_own_programs_close_and_a_window_of_the_user_stays(api):
    desk = WindowsDesk(api)
    desk.take_in(1)
    assert leaving.close_programs(api, desk) == []
    # what is left without a window ends with the job
    assert list(api.there) == [1] and api.bound and api.flashed == []


def test_a_program_that_asks_about_unsaved_work_stays_open(api):
    api.there[2].unsaved = True
    helper, server, other = OURS + 1, OURS + 2, OURS + 3
    api.running |= {helper: OURS, server: 1, other: 1}
    api.open(3, "Notes", (0, 0, 9, 9), other)
    left = leaving.close_programs(api, WindowsDesk(api))
    assert sorted(left) == ["Paint", "Save changes?"]
    assert set(api.running) == {OURS, helper} and not api.bound
    assert sorted(api.flashed) == [2, 902] and 3 not in api.there
