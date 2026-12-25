"""Whose a window is on a Mac, where one program has windows of both."""

import pytest

from kohakuterrarium.computer.macos.hand.leaving import close_programs
from kohakuterrarium.computer.macos.hand.names import names_in
from kohakuterrarium.computer.macos.hand.playing import Playing
from kohakuterrarium.computer.macos.hand.user import FrontGuard
from tests.helpers.computer.fake_mac import OURS, PAINT, USERS, FakeMac, desk_on

BOX = (100, 100, 400, 300)


@pytest.fixture
def mac():
    mac = FakeMac()
    mac.open(1, USERS, "Diary", (0, 25, 900, 700))
    return mac


def test_a_window_is_the_creatures_only_when_it_came_with_its_step(mac):
    desk, owners, user = desk_on(mac)

    def own():
        return {window.id for window in desk.windows()}

    # one that opens while no step runs, and one the user opens during a step
    mac.open(2, USERS, "New mail", BOX)
    assert own() == set()
    step = owners.begin(on=1, process=USERS)
    mac.now += 1
    assert own() == set()
    mac.user_types(USERS, 1)
    user.look()
    mac.open(3, USERS, "Opened by the user", BOX)
    assert own() == set()
    owners.end(step)

    mac.now += 3
    step = owners.begin(on=1, process=USERS)
    mac.open(4, USERS, "Opened by the creature", BOX)
    owners.end(step)
    # a program that took nine seconds is still in time, a later one is not
    mac.now += 9
    mac.open(5, USERS, "Slow", BOX)
    assert own() == {4, 5}
    mac.now += 11
    mac.open(6, USERS, "Hours later", BOX)
    assert own() == {4, 5}


def test_a_program_a_script_started_keeps_its_windows_later_too(mac):
    desk, owners, _ = desk_on(mac)
    owners.end(owners.begin(names=names_in("open -g -a Paint")))
    owners.sessions.add(300)
    mac.sessions[301] = 300
    mac.programs |= {301: "/usr/bin/python3", OURS: f"{PAINT}/Contents/MacOS/Paint"}
    mac.starts[OURS] = mac.now
    mac.open(2, OURS, "Paint", BOX)
    assert [w.id for w in desk.windows()] == [2]
    mac.now += 60
    mac.open(3, 301, "Plot", BOX)
    mac.open(4, OURS, "Second picture", BOX)
    assert {w.id for w in desk.windows()} == {2, 3, 4}


def test_its_windows_come_inside_the_desk_and_back_from_the_dock(mac):
    desk, owners, _ = desk_on(mac)
    owners.begin(process=OURS)
    mac.open(2, OURS, "Far away", (1100, 700, 2000, 400))
    desk.windows()
    (window,) = desk.windows()
    assert (window.x, window.y, window.width, window.height) == (0, 400, 1200, 400)
    mac.change(2, seen=False, put_away=True)
    desk.windows()
    assert mac.there[2].seen


def test_the_front_goes_back_to_the_user_unless_they_chose_it(mac):
    desk, owners, user = desk_on(mac)
    brought = []

    def bring(process, window):
        brought.append((process, window))
        mac.in_front = process

    guard = FrontGuard(mac, owners, user, bring, mac.clock)
    owners.begin(process=OURS)
    mac.programs[OURS] = f"{PAINT}/Contents/MacOS/Paint"
    mac.in_front = OURS
    guard.look()
    assert brought == [(USERS, 1)] and mac.in_front == USERS
    # a click of the user on the creature's window
    mac.buttons += 1
    mac.in_front = OURS
    user.look()
    guard.look()
    assert len(brought) == 1


@pytest.mark.parametrize("name", ["zh Pinyin", "CapsLock hint"])
def test_words_of_an_input_method_count_as_typing(mac, name):
    """They choose a word with no key for a while, and their text is not finished."""
    is_method = name.startswith("zh")
    mac.programs[50] = "/System/Library/Input Methods/SCIM.app/Contents/MacOS/SCIM"
    mac.programs[51] = "/usr/libexec/hint"
    _, _, user = desk_on(mac)
    mac.user_types(USERS, 1)
    user.look()
    mac.open(8, 50 if is_method else 51, "", (200, 200, 150, 40), layer=101)
    mac.now += 5
    user.look()
    assert user.works_in(1, USERS) is is_method


def test_the_end_closes_what_is_the_creatures_and_ends_nothing_of_the_user(mac):
    desk, owners, _ = desk_on(mac)
    mac.programs[OURS] = f"{PAINT}/Contents/MacOS/Paint"
    step = owners.begin(on=1, process=USERS)
    owners.opened(step, OURS, True)
    mac.open(2, USERS, "In the program of the user", BOX)
    mac.open(3, OURS, "Saved", BOX)
    # a program of a script without any window
    owners.sessions.add(300)
    mac.programs[301], mac.sessions[301] = "/usr/bin/yes", 300
    assert close_programs(mac, desk, owners) == []
    assert set(mac.there) == {1}
    assert mac.ended == [OURS, 301]


def test_a_document_that_was_never_saved_stays_and_asks(mac, monkeypatch):
    """TextEdit closes it without a question when it quits as a whole."""
    monkeypatch.setattr("kohakuterrarium.computer.macos.hand.leaving.CLOSE_S", 0.0)
    desk, owners, _ = desk_on(mac)
    mac.programs[OURS] = f"{PAINT}/Contents/MacOS/Paint"
    owners.end(step := owners.begin())
    owners.opened(step, OURS, True)
    mac.open(2, OURS, "Not saved", BOX, unsaved=True)
    mac.open(3, OURS, "Saved", BOX)
    assert close_programs(mac, desk, owners) == ["Not saved"]
    assert set(mac.there) == {1, 2} and mac.ended == []


def test_a_program_with_a_window_of_the_user_is_not_quit(mac, monkeypatch):
    monkeypatch.setattr("kohakuterrarium.computer.macos.hand.leaving.CLOSE_S", 0.0)
    desk, owners, user = desk_on(mac)
    mac.programs[OURS] = f"{PAINT}/Contents/MacOS/Paint"
    owners.end(step := owners.begin())
    owners.opened(step, OURS, True)
    mac.open(2, OURS, "Not saved", BOX, unsaved=True)
    desk.windows()
    # the user began to use the creature's program too
    mac.now += 20
    mac.user_types(OURS, 2)
    user.look()
    mac.open(3, OURS, "Of the user", BOX)
    assert close_programs(mac, desk, owners) == ["Not saved"]
    assert set(mac.there) == {1, 2, 3} and mac.ended == []


def test_only_programs_of_the_creature_alone_are_heard(mac):
    desk, owners, user = desk_on(mac)
    heard = Playing(mac, owners)
    page, music = 78, 11
    mac.programs |= {OURS: f"{PAINT}/Contents/MacOS/Paint", page: "/WebContent"}
    mac.programs[music] = "/Applications/Music.app/Contents/MacOS/Music"
    # the page of the program is a process of the system
    mac.works_for[page] = OURS
    mac.sounds = {1: USERS, 2: OURS, 3: page, 4: music, 5: 301}
    owners.sessions.add(300)
    mac.sessions[301] = 300
    owners.end(step := owners.begin())
    owners.opened(step, OURS, True)
    mac.open(2, OURS, "Paint", BOX)
    desk.windows()
    assert heard(set()) == {2, 3, 5}
    # the user opens a window of it for themselves, which plays too
    mac.now += 60
    mac.user_types(OURS, 2)
    user.look()
    mac.open(3, OURS, "Of the user", BOX)
    desk.windows()
    assert heard(set()) == {5}
