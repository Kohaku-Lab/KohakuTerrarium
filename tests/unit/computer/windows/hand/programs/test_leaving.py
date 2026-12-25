"""The end of a desk: programs close, and nothing of the user is lost with them."""

from dataclasses import replace

import pytest

from kohakuterrarium.computer.windows.hand.desk.arrivals import GRACE_S, Arrivals
from kohakuterrarium.computer.windows.hand.desk.documents import Document
from kohakuterrarium.computer.windows.hand.desk.user import FrontGuard
from kohakuterrarium.computer.windows.hand.programs import leaving
from tests.helpers.computer.fake_windows import OURS, USERS, FakeApi, FakeTabs, desk_of


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(leaving, "CLOSE_S", 0.05)
    monkeypatch.setattr(leaving, "ASK_EVERY_S", 0.01)
    api = FakeApi()
    api.open(1, "Krita", (0, 0, 900, 700), USERS)
    api.open(2, "Paint", (0, 0, 400, 300))
    return api


def test_its_own_programs_close_and_a_window_of_the_user_stays(api):
    desk = desk_of(api)
    desk.take_in(1)
    desk.windows()
    assert leaving.close_programs(api, desk) == []
    # what is left without a window ends with the job
    assert list(api.there) == [1] and api.bound and api.flashed == []


def test_a_program_that_asks_about_unsaved_work_stays_open(api):
    api.there[2].unsaved = True
    helper, server, other = OURS + 1, OURS + 2, OURS + 3
    api.running |= {helper: OURS, server: 1, other: 1}
    api.open(3, "Notes", (0, 0, 9, 9), other)
    left = leaving.close_programs(api, desk_of(api))
    assert sorted(left) == ["Paint", "Save changes?"]
    assert set(api.running) == {OURS, helper} and not api.bound
    assert sorted(api.flashed) == [2, 902] and 3 not in api.there


MINE = Document((9, 3), "notes", chosen=True)
THEIRS = Document((9, 1), "diary.txt")
SAME_NAME = Document((9, 2), "notes")


@pytest.fixture
def notepad(api):
    """Notepad came with the file of the creature and the tabs of the user."""
    api.close(2)
    tabs = FakeTabs()
    arrivals = Arrivals(api, lambda: api.now)
    desk = desk_of(api, arrivals, tabs)
    step = arrivals.begin("notepad C:/work/notes.txt")
    api.open(5, "notes.txt - Notepad", (0, 0, 800, 600), 20)
    api.files[20], api.began[20] = "C:/Notepad.exe", float("inf")
    tabs.there[5] = [THEIRS, SAME_NAME, MINE]
    arrivals.end(step)
    return desk, tabs


def settle(desk):
    """Two looks that see the same tabs."""
    desk.meet_new()
    desk.meet_new()


def test_an_old_tab_of_the_same_name_that_is_there_first_is_not_taken(api, notepad):
    desk, tabs = notepad
    tabs.there[5] = [THEIRS, replace(SAME_NAME, chosen=True)]
    desk.meet_new()
    tabs.there[5] = [THEIRS, SAME_NAME, MINE]
    settle(desk)
    leaving.close_programs(api, desk)
    assert tabs.there[5] == [THEIRS, SAME_NAME]


@pytest.mark.parametrize("process", [20, OURS])
def test_only_the_creatures_own_tab_closes_beside_tabs_of_the_user(
    api, notepad, process
):
    desk, tabs = notepad
    api.there[5].process = process
    api.files[process] = "C:/Notepad.exe"
    desk.windows()
    (window,) = desk.windows()
    # it is told as one of the user, and stays where it is
    assert window.users and api.there[5].box == (0, 0, 800, 600)
    assert leaving.close_programs(api, desk) == []
    assert 5 in api.there and tabs.there[5] == [THEIRS, SAME_NAME]
    assert OURS in api.running or process != OURS


def test_old_tabs_that_come_late_during_a_step_stay_the_users(api, notepad):
    desk, tabs = notepad
    tabs.there[5] = [THEIRS]
    desk.meet_new()
    desk.documents.before(5)
    tabs.there[5] = [THEIRS, SAME_NAME, MINE]
    desk.documents.after(5)
    settle(desk)
    leaving.close_programs(api, desk)
    assert tabs.there[5] == [THEIRS, SAME_NAME]


def test_closing_its_tab_does_not_take_the_keyboard_from_the_user(api, notepad):
    """They type elsewhere; the letters must not go into their old documents."""
    desk, tabs = notepad
    settle(desk)
    api.now = 60.0
    api.front_window, api.idle, api.may_set_front = 1, 20, 0
    guard = FrontGuard(api, desk)
    fronts = []

    def comes_forward(window):
        api.raise_front(window)
        guard.look()
        fronts.append(api.front_window)

    tabs.on_close = comes_forward
    leaving.close_programs(api, desk)
    assert tabs.there[5] == [THEIRS, SAME_NAME] and fronts == [1]


def test_a_tab_the_user_opens_between_two_steps_is_theirs(api, notepad):
    desk, tabs = notepad
    tabs.there[5] = [MINE]
    desk.windows()
    assert not desk.windows()[0].users
    letter, second = Document((9, 4), "letter.txt"), Document((9, 5), "second.txt")
    tabs.there[5] += [letter]
    desk.documents.before(5)
    tabs.there[5] += [second]
    desk.documents.after(5)
    leaving.close_programs(api, desk)
    assert 5 in api.there and tabs.there[5] == [letter]


def test_a_tab_that_shows_something_else_now_is_not_closed(api, notepad):
    desk, tabs = notepad
    settle(desk)
    changed = Document(MINE.key, "diary-2.txt")
    tabs.there[5] = [changed]
    leaving.close_programs(api, desk)
    assert 5 in api.there and tabs.there[5] == [changed]


def test_an_own_tab_with_unsaved_text_stays_and_asks_the_user(api, notepad):
    desk, tabs = notepad
    settle(desk)
    tabs.unsaved = {"notes"}
    assert leaving.close_programs(api, desk) == ["notes.txt - Notepad"]
    assert api.flashed == [5]


def test_a_window_the_user_may_have_opened_in_an_own_program_stays(api):
    now = [0.0]
    desk = desk_of(api, Arrivals(api, lambda: now[0]))
    desk.windows()
    now[0], api.idle = GRACE_S + 1, 100
    api.open(3, "contract.docx", (0, 0, 9, 9))
    desk.windows()
    assert leaving.close_programs(api, desk) == []
    assert list(api.there) == [1, 3] and OURS in api.running and not api.bound


@pytest.mark.parametrize("met", [True, False])
def test_a_program_that_does_not_answer_is_left_alone(api, notepad, met):
    desk, tabs = notepad
    if met:
        settle(desk)
    tabs.silent = {5}
    leaving.close_programs(api, desk)
    assert 5 in api.there and tabs.there[5] == [THEIRS, SAME_NAME, MINE]
