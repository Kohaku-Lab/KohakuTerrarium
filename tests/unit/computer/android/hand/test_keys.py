"""Names of keys, and the numbers Android has for them."""

import pytest

from kohakuterrarium.computer.android.hand.keys import key_code, modifier, split


@pytest.mark.parametrize(
    "combo, keys",
    [
        ("ctrl+shift+s", ["ctrl", "shift", "s"]),
        ("ctrl++", ["ctrl", "+"]),
        ("+", ["+"]),
        ("", []),
        ("back", ["back"]),
    ],
)
def test_a_combination_is_split_at_its_plus_signs(combo, keys):
    assert split(combo) == keys


@pytest.mark.parametrize(
    "name, code",
    [
        *(("a", 29), ("Z", 54), ("0", 7), ("9", 16), ("F12", 142), ("Enter", 66)),
        *(("Back", 4), ("home", 3), ("recents", 187), ("/", 76), ("ctrl", 113)),
        ("nothing", None),
    ],
)
def test_the_number_of_a_key(name, code):
    assert key_code(name) == code


def test_only_some_keys_change_others():
    assert modifier("Ctrl") and modifier("shift") != modifier("alt")
    assert modifier("a") == 0
