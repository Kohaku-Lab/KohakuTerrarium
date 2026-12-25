"""What the user does at the desktop they share with a creature."""

import pytest

from kohakuterrarium.computer.windows.hand.desk.arrivals import Arrivals
from kohakuterrarium.computer.windows.hand.desk.user import FrontGuard, UserWatch
from tests.helpers.computer.fake_windows import USERS, FakeApi, desk_of


@pytest.fixture
def api():
    api = FakeApi()
    api.open(1, "Bank", (0, 0, 900, 700), USERS)
    api.front_window = 1
    return api


def guard_of(api, *taken) -> FrontGuard:
    desk = desk_of(api)
    for window in taken:
        desk.take_in(window)
    return FrontGuard(api, desk)


def test_the_front_goes_back_to_the_user_unless_they_took_it(api):
    guard = guard_of(api)
    api.open(2, "Paint", (100, 50, 400, 300))
    api.front_window = 2
    assert guard.look() and api.front_window == 1
    assert not guard.look()
    # what has just come took the front while they were typing
    api.front_window, api.idle, api.may_set_front = 2, 20, 1
    assert guard.look() and api.front_window == 1
    assert not guard.look()
    # a click of the user on the window is their own wish
    api.front_window, api.pointer_at, api.may_set_front = 2, (150, 90), 1
    # the pointer may just lie there while they type
    assert guard.look() and api.front_window == 1
    assert not guard.look()
    api.front_window, api.button = 2, True
    assert not guard.look() and api.front_window == 2


def test_the_front_that_is_given_back_is_the_users_latest(api):
    guard = guard_of(api)
    api.open(5, "Mail", (0, 0, 10, 10), USERS)
    api.front_window = 5
    assert not guard.look()
    api.open(2, "Paint", (100, 50, 400, 300))
    api.front_window = 2
    assert guard.look() and api.front_window == 5


def test_the_front_goes_back_each_time_a_program_opens(api):
    guard = guard_of(api)
    for window in (2, 3, 4):
        api.open(window, "Notes", (100, 50, 400, 300))
        api.front_window = window
        # an earlier window of the creature may be next, and steps back as well
        for _ in range(5):
            guard.look()
        assert api.front_window == 1
        # still open for the creature
        assert not any(api.is_minimised(there) for there in api.windows())


def test_a_program_that_is_hidden_while_it_opens_is_shown_again(api):
    guard = guard_of(api)
    api.may_set_front = 0
    api.open(2, "Calculator", (100, 50, 400, 300))
    api.front_window = 2
    guard.look()
    api.order.remove(2)
    guard.look()
    api.order.append(2)
    guard.look()
    assert api.front_window == 1 and not api.is_minimised(2)


def test_a_program_that_takes_the_front_before_it_is_shown(api):
    """Explorer does; Windows minimises only what is there."""
    guard = guard_of(api)
    api.may_set_front = 0
    api.open(2, "work - Explorer", (100, 50, 400, 300))
    api.order.remove(2)
    api.front_window = 2
    assert not guard.look() and not api.is_minimised(2)
    api.order.insert(0, 2)
    guard.look()
    guard.look()
    assert api.front_window == 1 and not api.is_minimised(2)


def test_a_window_of_the_user_is_never_minimised(api):
    api.open(5, "Krita", (0, 0, 900, 700), USERS)
    guard = guard_of(api, 5)
    api.may_set_front = 0
    api.front_window = 1
    guard.look()
    api.front_window = 5
    guard.look()
    assert not api.is_minimised(5)


def test_a_dialog_stays_in_front_only_over_the_window_the_user_has_there(api):
    api.open(5, "Krita", (0, 0, 900, 700), USERS)
    guard = guard_of(api, 5)
    api.open(6, "Scale image", (0, 0, 90, 70), USERS, owner=5)
    api.front_window = 6
    assert guard.look() and api.front_window == 1
    api.front_window, api.idle = 5, 20
    assert not guard.look()
    api.front_window, api.idle = 6, 60_000
    assert not guard.look() and api.front_window == 6


def test_typing_and_clicking_is_work_in_a_window_and_moving_is_not(api):
    now = [0.0]
    api.open(2, "Notes", (0, 0, 9, 9), USERS)
    api.open(3, "Find", (0, 0, 9, 9), USERS, owner=1)
    watch = UserWatch(api, lambda: now[0])
    assert not watch.works_in(1)

    def look(after, *pointer_at):
        now[0] += after
        api.idle += 1
        if pointer_at:
            api.pointer_at = pointer_at
        watch.look()

    # the hand sets out by less than a pixel, moves on, and comes to rest the same way
    now[0] = 2.0
    watch.look()
    look(0.02)
    look(0.02)
    look(0.02, 5, 5)
    look(0.02)
    look(0.09)
    assert not watch.works_in(1) and watch.untouched_s() > 1
    look(0.5)
    assert watch.works_in(1) and watch.works_in(3) and not watch.works_in(2)
    assert watch.untouched_s() == 0
    now[0] += 1.9
    watch.look()
    assert watch.works_in(1) and not watch.works_in(1, within=1)
    # a move after the last key does not take back that one
    look(0, 6, 6)
    assert watch.works_in(1)
    now[0] += 0.4
    assert not watch.works_in(1)

    # a drag moves the pointer, with the button down
    api.pointer_at, api.button = (9, 9), True
    watch.look()
    assert watch.works_in(1)


@pytest.mark.parametrize("may_set_front", [0, 1])
@pytest.mark.parametrize("was_put_away", [True, False])
def test_a_script_that_calls_up_a_window_of_the_user(api, was_put_away, may_set_front):
    """Their Notepad was open; the file of the creature opens as a tab in it."""
    arrivals = Arrivals(api)
    guard = FrontGuard(api, desk_of(api, arrivals))
    api.may_set_front, api.files[20] = may_set_front, "C:/Notepad.exe"
    api.open(4, "Mail", (0, 0, 90, 70), USERS)
    api.open(5, "diary.txt - Notepad", (0, 0, 90, 70), 20, minimised=was_put_away)
    api.order = [1, 5, 4]
    arrivals.begin("notepad notes.txt")
    api.raise_front(5)
    for _ in range(3):
        guard.look()
    assert api.front_window == 1 and api.is_minimised(5) == was_put_away
    # one that was open lies where it was, not under everything
    assert was_put_away or api.order.index(5) < api.order.index(4)


@pytest.mark.parametrize("own", [True, False])
@pytest.mark.parametrize("idle", [60_000, 20])
def test_a_click_of_the_creature_never_takes_the_keyboard(api, own, idle):
    """The program comes to the front, also while the user types elsewhere."""
    now = [0.0]
    arrivals = Arrivals(api, lambda: now[0])
    api.open(5, "notes.txt - Notepad", (100, 50, 90, 70), 77 if own else 20)
    desk = desk_of(api, arrivals)
    if not own:
        desk.take_in(5)
    guard = FrontGuard(api, desk)
    desk.windows()
    now[0], api.may_set_front, api.idle = 60.0, 0, idle
    step = arrivals.begin(on=5)
    api.raise_front(5)
    for _ in range(3):
        guard.look()
    assert api.front_window == 1 and not api.is_minimised(5)
    arrivals.end(step)
    now[0] += 2
    # when nothing is being done there, they went to it themselves
    api.raise_front(5)
    api.idle = 20
    guard.look()
    assert api.front_window == 5


def test_the_front_goes_back_when_a_menu_of_a_running_program_closes(api):
    """The popup of a menu comes to the front before Windows says whose it is."""
    arrivals = Arrivals(api)
    desk = desk_of(api, arrivals)
    guard = FrontGuard(api, desk)
    api.files[20], api.began[20] = "C:/Notepad.exe", float("inf")
    step = arrivals.begin("notepad notes.txt")
    api.open(5, "notes.txt - Notepad", (100, 50, 90, 70), 20)
    desk.windows()
    arrivals.end(step)
    # the click on the menu is a step of its own, a while later
    arrivals.begin(on=5)
    api.began[20], api.may_set_front = 0.0, 0
    popup = api.open(6, "", (100, 50, 9, 9), 20)
    api.front_window = 6
    guard.look()
    popup.owner, api.front_window = 5, 5
    # the closed menu is hidden, not gone
    api.order.remove(6)
    assert guard.look() and api.front_window == 1


@pytest.mark.parametrize("closes", [True, False])
def test_the_next_window_of_the_user_stays_when_they_leave_theirs(api, closes):
    """Their old folders are open, and a script has just opened another one."""
    arrivals = Arrivals(api)
    guard = FrontGuard(api, desk_of(api, arrivals))
    api.files[20], api.may_set_front = "C:/explorer.exe", 0
    api.open(4, "pictures - Explorer", (0, 0, 90, 70), 20)
    api.open(5, "letters - Explorer", (0, 0, 90, 70), 20)
    api.order = [1, 5, 4]
    arrivals.end(arrivals.begin("explorer C:/work"))
    api.close(1) if closes else api.minimise(1)
    api.front_window = 5
    for _ in range(5):
        guard.look()
    assert api.front_window == 5
    assert not api.is_minimised(4) and not api.is_minimised(5)


def test_a_menu_that_stays_in_front_gives_way(api):
    now = [0.0]
    clock = lambda: now[0]  # noqa: E731
    arrivals = Arrivals(api, clock)
    api.open(2, "pic - Paint", (100, 50, 400, 300))
    desk = desk_of(api, arrivals)
    guard = FrontGuard(api, desk, clock)
    desk.windows()
    now[0], api.may_set_front, api.idle = 60.0, 0, 20
    arrivals.begin(on=2)
    api.open(3, "", (100, 50, 9, 9), owner=2)
    api.front_window = 3
    for _ in range(4):
        guard.look()
        now[0] += 0.03
    assert api.front_window == 1


def test_a_front_that_only_seemed_to_go_back_is_given_back_again(api):
    """Windows says yes, and the program keeps the front all the same."""
    now = [0.0]
    guard = FrontGuard(api, desk_of(api), lambda: now[0])
    api.open(2, "work - Explorer", (100, 50, 400, 300))
    api.front_window, api.bring_front = 2, lambda window: True
    for _ in range(4):
        guard.look()
        now[0] += 0.03
    assert api.front_window == 1 and not api.is_minimised(2)


@pytest.mark.parametrize("comes_after_s", [0.0, 0.4])
def test_a_dialog_of_qt_has_time_to_open_before_it_is_minimised(api, comes_after_s):
    """MuseScore ends when its dialog closes that was minimised while it opened; one
    that comes late must not keep the front because the click is long over."""
    now = [0.0]
    clock = lambda: now[0]  # noqa: E731
    arrivals = Arrivals(api, clock)
    desk = desk_of(api, arrivals)
    guard = FrontGuard(api, desk, clock)
    api.may_set_front = 0
    api.open(2, "song - MuseScore", (100, 50, 400, 300), USERS)
    desk.take_in(2)
    arrivals.end(arrivals.begin(on=2))
    now[0] += comes_after_s
    kind = "Qt6102QWindowIcon"
    api.open(3, "Properties", (100, 50, 90, 90), USERS, owner=2, kind=kind)
    api.front_window, came = 3, now[0]
    while now[0] - came < 0.38:
        guard.look()
        assert api.front_window == 3 and not api.is_minimised(3)
        now[0] += 0.03
    while now[0] - came < 0.6:
        guard.look()
        now[0] += 0.03
    assert api.front_window == 1


def test_a_program_that_keeps_the_front_does_not_flicker(api):
    now = [0.0]
    guard = FrontGuard(api, desk_of(api), lambda: now[0])
    api.may_set_front = 0
    api.open(2, "work - Explorer", (100, 50, 400, 300))
    api.front_window, minimised = 2, []

    def minimise(window):
        api.there[window].minimised = True
        minimised.append(now[0])

    api.minimise = minimise
    while now[0] < 20:
        guard.look()
        now[0] += 0.02
    assert len(minimised) <= 5 and not api.is_minimised(2)
