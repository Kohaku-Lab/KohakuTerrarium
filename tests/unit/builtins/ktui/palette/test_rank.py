"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.palette.rank`."""

import pytest

from kohakuterrarium.builtins.ktui.palette.entry import COMMAND, Entry
from kohakuterrarium.builtins.ktui.palette.rank import found

ENTRIES = [
    Entry("Allow tool: bash?", "python -m pytest", "needs you · coder"),
    Entry("reviewer", "idle · openai/gpt-6-luna", "creature"),
    Entry("#review", "ready to look at", "channel"),
    Entry("/model", "switch the model", COMMAND),
    Entry("/retry", "repeat the last turn", COMMAND),
    Entry("/theme", "colour theme (remembered)", COMMAND),
    Entry("/older", "load the older turns", COMMAND),
    Entry("gpt-6-luna", "openai", "model for coder"),
    Entry("repeat_guard", "on · stops a call that keeps failing", "plugin"),
    Entry("keys", "sign-ins", "settings", words="secret"),
]


def test_nothing_typed_keeps_the_order_given():
    assert found(ENTRIES, "") == found(ENTRIES, "  ") == ENTRIES


@pytest.mark.parametrize(
    "typed, names",
    [
        # a name beats what is said about another
        ("luna", "gpt-6-luna reviewer"),
        ("repe", "repeat_guard /retry"),
        # every word has to be there, in any order
        ("guard repeat", "repeat_guard"),
        ("review luna", "reviewer"),
        ("review nothing", ""),
        # the whole name first, whatever its marks and case; equals keep their order
        ("REVIEW", "#review reviewer"),
        ("#re", "#review"),
        ("revie", "reviewer #review"),
        ("secret", "keys"),
        # a slash lists commands only, and what follows a command is its own
        ("/", "/model /retry /theme /older"),
        ("/the", "/theme /model /retry /older"),
        ("/repe", "/retry"),
        ("/model ", "/model"),
        ("/model luna 6", "/model"),
        ("/mod luna", ""),
    ],
)
def test_what_is_found_and_in_which_order(typed, names):
    assert [e.name for e in found(ENTRIES, typed)] == names.split()


def test_a_name_starting_with_it_comes_first_then_a_part_then_the_middle():
    names = ["overview", "code-view", "view", "viewer"]
    ranked = found([Entry(n) for n in names], "view")
    assert [e.name for e in ranked] == ["view", "viewer", "code-view", "overview"]
