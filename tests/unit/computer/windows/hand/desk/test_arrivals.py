"""Whose a window is that comes while a creature works on the user's own desktop.

A wrong answer closes a window of the user at the end, or leaves the creature blind.
"""

import pytest

from kohakuterrarium.computer.windows.hand.desk.arrivals import (
    CREATURES,
    DOUBTFUL,
    GRACE_S,
    USERS,
    Arrivals,
)
from kohakuterrarium.computer.windows.hand.playing import Playing
from tests.helpers.computer.fake_windows import OURS, FakeApi
from tests.helpers.computer.fake_windows import USERS as OTHER

BEGAN = 1000.0
NOTEPAD = r"C:\Program Files\WindowsApps\Notepad\Notepad.exe"
OPEN_NOTES = r"notepad 'J:\work\notes.txt'"


class Clock:
    now = 50.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def api():
    api = FakeApi()
    api.open(1, "Bank", (0, 0, 900, 700), OTHER)
    api.files = {OTHER: r"C:\Windows\explorer.exe", 20: NOTEPAD}
    return api


@pytest.fixture
def arrivals(api, clock):
    return Arrivals(api, clock, lambda: BEGAN)


@pytest.mark.parametrize(
    ("code", "fresh", "idle", "title", "whose"),
    [
        (OPEN_NOTES, True, 0, "notes.txt - Notepad", CREATURES),
        # neither the program nor the file is in the script
        (r"ii J:\work\report.odt", True, 0, "report.odt - Writer", CREATURES),
        ("python make.py", True, 60_000, "Notepad", CREATURES),
        ("python make.py", True, 0, "Notepad", USERS),
        # the program was running, and the user may have opened a window of it
        (OPEN_NOTES, False, 60_000, "notes.txt - Notepad", CREATURES),
        (OPEN_NOTES, False, 0, "notes.txt - Notepad", USERS),
        ("python make.py", False, 60_000, "Message", USERS),
        # a folder in the script is no program
        (r"dir C:\Notepad\x", True, 0, "Notepad", USERS),
    ],
)
def test_a_program_outside_the_group_is_the_creatures_only_when_certain(
    api, arrivals, clock, code, fresh, idle, title, whose
):
    step = arrivals.begin(code)
    clock.now += 1
    api.began[20], api.idle = BEGAN + (1 if fresh else -1), idle
    api.open(2, title, (0, 0, 9, 9), 20)
    api.open(3, "Save as", (0, 0, 9, 9), 20, owner=2)
    arrivals.end(step)
    assert [arrivals.kind(window) for window in (1, 2, 3)] == [USERS, whose, whose]


@pytest.mark.parametrize(
    ("code", "whose"), [(OPEN_NOTES, CREATURES), ("python make.py", USERS)]
)
def test_a_mouse_that_moves_opens_nothing_that_the_step_names(api, clock, code, whose):
    """The program was running already, and nothing was pressed since the step began."""
    arrivals = Arrivals(api, clock, lambda: BEGAN, untouched_s=lambda: 9.0)
    arrivals.begin(code)
    clock.now += 1
    api.began[20], api.idle = BEGAN - 1, 0
    api.open(2, "notes.txt - Notepad", (0, 0, 9, 9), 20)
    assert arrivals.kind(2) == whose


def test_an_empty_frame_is_judged_once_the_program_is_in_it(api, arrivals):
    """Until then it is of the step that is being done, and does not get the front."""
    api.files[21], api.began[21] = r"C:\Apps\CalculatorApp.exe", BEGAN + 1
    step = arrivals.begin("calc")
    api.idle = 0
    frame = api.open(2, "Calculator", (0, 0, 9, 9), 21, empty=True)
    assert arrivals.kind(2) == DOUBTFUL and arrivals.just_came(2)
    frame.empty = False
    assert arrivals.kind(2) == CREATURES
    arrivals.end(step)


def test_what_kohakuterrarium_opens_itself_is_the_creatures(
    api, arrivals, clock, monkeypatch
):
    """Its browser is no program of the group, and the user's may be the same one."""
    kt, driver, browser, users = 70, 71, 72, 73
    below = {kt: 1, driver: kt, browser: driver, users: 1}
    monkeypatch.setattr(api, "parents", lambda: below)
    api.idle = 0
    step = arrivals.begin(of=kt)
    api.open(2, "Shop - Chrome", (0, 0, 9, 9), browser)
    api.open(3, "Mail - Chrome", (0, 0, 9, 9), users)
    assert [arrivals.kind(window) for window in (2, 3)] == [CREATURES, USERS]
    arrivals.end(step)
    clock.now += GRACE_S + 1
    step = arrivals.begin(on=2)
    api.open(4, "Popup - Chrome", (0, 0, 9, 9), browser)
    api.open(5, "News - Chrome", (0, 0, 9, 9), users)
    assert [arrivals.kind(window) for window in (4, 5)] == [CREATURES, USERS]
    arrivals.end(step)


def test_what_comes_long_after_a_step_is_the_users(api, arrivals, clock):
    arrivals.end(arrivals.begin(OPEN_NOTES))
    clock.now += GRACE_S + 1
    api.began[20] = BEGAN + 1
    api.open(2, "notes.txt - Notepad", (0, 0, 9, 9), 20)
    assert arrivals.kind(2) == USERS


def test_a_later_window_in_the_creatures_program_may_be_the_users(api, arrivals, clock):
    arrivals.end(arrivals.begin("winword a.docx"))
    api.open(2, "a.docx", (0, 0, 9, 9), OURS)
    assert arrivals.kind(2) == CREATURES
    clock.now += GRACE_S + 1
    api.idle = 100
    api.open(3, "contract.docx", (0, 0, 9, 9), OURS)
    assert arrivals.kind(3) == DOUBTFUL
    api.idle = 60_000
    api.open(4, "b.docx", (0, 0, 9, 9), OURS)
    assert arrivals.kind(4) == CREATURES


def test_a_number_that_windows_gives_out_again_is_judged_again(api, arrivals, clock):
    api.open(2, "Mail", (0, 0, 9, 9), OTHER)
    assert arrivals.kind(2) == USERS
    api.close(2)
    arrivals.end(arrivals.begin(OPEN_NOTES))
    api.close(1)
    step = arrivals.begin(OPEN_NOTES)
    api.began[20] = BEGAN + 1
    api.open(2, "notes.txt - Notepad", (0, 0, 9, 9), 20)
    arrivals.end(step)
    assert arrivals.kind(2) == CREATURES


def test_an_app_that_windows_started_for_the_creature_is_heard(api, arrivals, clock):
    """An app of the Store is no child of the desk; a program with a window of the user
    is not heard, as it may play for them."""
    heard = Playing(api, arrivals, lambda: BEGAN)
    api.files |= {30: r"C:\Program Files\WindowsApps\Player\Player.exe"}
    api.began |= {30: BEGAN + 1}
    api.running[31] = 30
    step = arrivals.begin("start player:")
    clock.now += 1
    api.open(2, "Player", (0, 0, 9, 9), 30)
    # nobody has judged the window yet
    assert 30 not in heard()
    assert arrivals.kind(2) == CREATURES
    arrivals.end(step)
    assert {OURS, 30, 31} <= heard() and OTHER not in heard()
    clock.now += GRACE_S + 60
    api.idle = 0
    api.open(3, "Player of the user", (0, 0, 9, 9), 30)
    assert arrivals.kind(3) == USERS and 30 not in heard()
