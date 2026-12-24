"""The keys a page gets: names, codes of an American keyboard, and typed signs."""

import pytest

from kohakuterrarium.computer.windows.hand.entrance.keys import key_event
from kohakuterrarium.computer.windows.hand.keys import split_keys


@pytest.mark.parametrize(
    ("keys", "event"),
    [
        ("s", ("s", "KeyS", 83, 0, "s")),
        ("ctrl+s", ("s", "KeyS", 83, 2, None)),
        ("ctrl+shift+p", ("P", "KeyP", 80, 10, None)),
        ("shift+a", ("A", "KeyA", 65, 8, "A")),
        ("enter", ("Enter", "Enter", 13, 0, "\r")),
        ("shift+1", ("!", "Digit1", 49, 8, "!")),
        ("ctrl+`", ("`", "Backquote", 192, 2, None)),
        ("ctrl++", ("+", "Equal", 187, 2, None)),
        ("alt+f4", ("F4", "F4", 115, 1, None)),
        ("pagedown", ("PageDown", "PageDown", 34, 0, None)),
    ],
)
def test_a_key_is_what_that_key_is_on_a_keyboard(keys, event):
    said = key_event(*split_keys(keys))
    names = ("key", "code", "windowsVirtualKeyCode", "modifiers", "text")
    assert tuple(said.get(name) for name in names) == event


def test_a_key_that_does_not_exist_is_none():
    assert key_event([], "nokey") is None
