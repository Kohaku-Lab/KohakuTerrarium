"""Which command an entry of a menu or a shortcut stands for."""

import pytest

from kohakuterrarium.computer.windows.hand.keys import split_keys
from kohakuterrarium.computer.windows.hand.menus import Entry, MenuError, Menus
from tests.helpers.computer.fake_windows import FakeMenuCalls

BAR = (
    Entry(
        "File",
        opens=(
            Entry("Save", "Ctrl+S", 1),
            Entry("Save As…", "Ctrl+Alt+S", 2),
            Entry("Reload", "Ctrl+R", 3, usable=False),
            Entry("Export", opens=(Entry("As PDF...", "", 4),)),
            Entry("Delete", "Del", 5),
        ),
    ),
    Entry("Ansicht", opens=(Entry("Größer", "Strg++", 6),)),
)


@pytest.fixture
def calls():
    return FakeMenuCalls({2: BAR})


@pytest.mark.parametrize(
    ("path", "command"),
    [
        ("File > Save", 1),
        ("file>save as...", 2),
        ("File > Save As", 2),
        ("File > Export > As PDF", 4),
    ],
)
def test_a_path_names_one_entry(calls, path, command):
    Menus(calls).choose(2, path)
    assert calls.sent == [(2, command)]


@pytest.mark.parametrize(
    ("window", "path", "helps"),
    [
        (2, "Edit > Copy", "File, Ansicht"),
        (2, "File > Print", "Save, Save As"),
        (2, "File > Export", "As PDF"),
        (2, "File > Save > Now", "Save"),
        (2, "File > Reload", "grey"),
        (3, "File > Save", "click"),
    ],
)
def test_what_cannot_be_chosen_says_what_can_and_does_nothing(
    calls, window, path, helps
):
    with pytest.raises(MenuError, match=helps):
        Menus(calls).choose(window, path)
    assert not calls.sent


@pytest.mark.parametrize(
    ("keys", "command"),
    [
        ("ctrl+s", 1),
        ("alt+ctrl+s", 2),
        ("delete", 5),
        ("ctrl++", 6),
        ("ctrl+shift+s", None),
        ("s", None),
        ("ctrl+r", None),
    ],
)
def test_a_shortcut_is_the_entry_with_exactly_these_keys(calls, keys, command):
    done = Menus(calls).press(2, *split_keys(keys))
    assert done == (command is not None)
    assert calls.sent == ([(2, command)] if command else [])
