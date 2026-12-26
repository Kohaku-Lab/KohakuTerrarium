"""``external/said.py``: what of a long conversation is given to a program as text."""

import pytest

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.external import said as said_module
from kohakuterrarium.external.said import said_before


@pytest.mark.parametrize(
    "room, given, cut",
    [
        (100, ["plum", "a plum", "pear", "a pear"], False),
        (12, ["pear", "a pear"], True),
        (3, ["ear"], True),
    ],
    ids=["all", "the newest that fits", "the end of one that is too long"],
)
def test_the_newest_part_is_given(monkeypatch, room, given, cut):
    monkeypatch.setattr(said_module, "SAID_LETTERS", room)
    conversation = Conversation()
    conversation.append("system", "You help.")
    for role, text in (
        ("user", "plum"),
        ("assistant", "a plum"),
        ("user", "pear"),
        ("assistant", "a pear"),
    ):
        conversation.append(role, text)
    text, left_out = said_before(conversation.get_messages())
    parts = [part.partition("]: ")[2] for part in text.split("\n\n")[1:-1]]
    assert (parts, left_out) == (given, cut)
    assert ("left out" in text) is cut


def test_nothing_said_is_nothing_given():
    assert said_before([]) == ("", False)
