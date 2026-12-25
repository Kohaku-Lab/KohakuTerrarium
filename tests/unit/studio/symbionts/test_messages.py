"""``studio/symbionts/messages.py`` and ``tools.py``."""

import pytest

from kohakuterrarium.studio.manage.manage import Manage
from kohakuterrarium.studio.symbionts.messages import as_message
from kohakuterrarium.studio.symbionts.tools import tools

PLACE = {"session": "fox", "creature": "ada"}


@pytest.mark.parametrize(
    "entry, sender, to, text",
    [
        ({"kind": "user", "text": "hi"}, "user", "claude", "hi"),
        ({"kind": "told", "text": "done"}, "claude", "user", "done"),
        ({"kind": "message", **PLACE, "text": "x"}, "fox/ada", "claude", "x"),
        # Somebody who manages KT too sits in no session.
        ({"kind": "message", "creature": "Ruby", "text": "x"}, "Ruby", "claude", "x"),
        (
            {"kind": "asks", **PLACE, "question": "q1", "text": "Go?", "choices": "yn"},
            "fox/ada",
            "claude",
            "asks q1: Go? [y | n]",
        ),
        ({"kind": "failed", **PLACE, "text": ""}, "fox/ada", "claude", "has failed"),
        (
            {"kind": "stopped", "session": "fox"},
            "fox",
            "claude",
            "was stopped by the user",
        ),
        (
            {"kind": "did", "do": "noted", "item": "g1", "state": "open", "text": "x"},
            "claude",
            "your list",
            "g1 [open] x",
        ),
        (
            {"kind": "did", "do": "wire", "place": "fox/ada", "text": "It goes on."},
            "claude",
            "fox/ada",
            "It goes on.",
        ),
        # Braces in words are words.
        (
            {"kind": "did", "do": "wrote", "session": "fox", "text": "{x} {0}"},
            "claude",
            "fox",
            "{x} {0}",
        ),
    ],
)
def test_an_entry_says_who_what_and_to_whom(entry, sender, to, text):
    message = as_message({"seq": 3, "at": 1.0, **entry}, "claude")
    assert (message["from"], message["to"], message["text"]) == (sender, to, text)
    assert message["id"] == "3" and message["own"] is (sender == "claude")


def test_its_tools_know_no_clock_and_change_nothing_of_a_gems():
    ours = {spec["name"]: spec for spec in tools()}
    theirs = {spec["name"]: spec for spec in Manage.tools()}
    assert set(ours) == set(theirs)
    for word in ("wake", "figure"):
        assert word not in ours["kt_work"]["parameters"]["properties"]
        assert word in theirs["kt_work"]["parameters"]["properties"]
    # `info` is a tool inside KT; here the table of actions comes along.
    assert "info(" not in str(ours)
    assert "remove_creature" in str(ours["kt_change"]["parameters"]["properties"])
