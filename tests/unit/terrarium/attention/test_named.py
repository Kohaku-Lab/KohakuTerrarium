"""Whom an ``@`` in a channel message names."""

import pytest

from kohakuterrarium.terrarium.attention.named import EVERYBODY, meant_by, names_in

TEAM = ("ann", "Ann Lee", "bob", "bob-2", "小明", "Zoë")


@pytest.mark.parametrize(
    ("text", "named", "others"),
    [
        ("@bob look", {"bob"}, []),
        ("(@BOB), and @ann.", {"bob", "ann"}, []),
        # The longest name is meant, and only as a whole.
        ("@Ann Lee and @bob-2", {"Ann Lee", "bob-2"}, []),
        ("@bobby", set(), ["bobby"]),
        # Chinese is written without spaces between words.
        ("@小明你看一下", {"小明"}, []),
        ("@bob你好", {"bob"}, []),
        ("@zoË", {"Zoë"}, []),
        # Only the one word is for everybody.
        ("@all stop", {EVERYBODY}, []),
        ("@All", {EVERYBODY}, []),
        ("@allies, @everyone, @here", set(), ["allies", "everyone", "here"]),
        # Neither an address, nor code, nor what is quoted.
        ("me@bob.example, x/@bob, @@bob", set(), []),
        ("`@bob` and\n```\n@ann\n```", set(), []),
        ("> @bob said\nyes", set(), []),
        ("~~~\n@bob never closed", set(), []),
        ("nobody", set(), []),
    ],
)
def test_names_are_found_as_they_are_written(text, named, others):
    assert names_in(text, TEAM) == (named, others)


def test_a_member_called_all_is_a_member():
    assert names_in("@all", ["all", "bob"])[0] == {"all"}
    assert names_in("@bob", ["Bob", "bob"])[0] == {"bob"}


def test_a_former_name_counts_until_somebody_else_has_it():
    team = {"c1": ("mara", ["root", "old"]), "c2": ("root", ["old"])}
    assert meant_by(team) == {"mara": "c1", "root": "c2", "c1": "c1", "c2": "c2"}
