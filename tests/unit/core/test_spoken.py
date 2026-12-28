"""``core/spoken.py``: which words of a turn begin a paragraph."""

import pytest

from kohakuterrarium.core.spoken import SpokenText

ROUND = ("assistant_round_start", {})
TOOL = ("tool_start", {})
BROKE = {"metadata": {"response_outcome": {"outcome": "incomplete"}}}
CUT = {"metadata": {"response_outcome": {"outcome": "unusable", "cut_call": {}}}}


@pytest.mark.parametrize(
    ("pieces", "whole"),
    [
        (["a", "b\n", "\nc"], "ab\n\nc"),
        ([ROUND, "\n", " a", TOOL, ROUND, "b"], "\n a\n\nb"),
        (["a\n", TOOL, "b"], "a\n\nb"),
        (["a\n\n\n", TOOL, "b"], "a\n\n\nb"),
        (["a", TOOL, "\n", "\n", "b", "c"], "a\n\nbc"),
        (["a", TOOL, "\n\n    b"], "a\n\n    b"),
        (["a", TOOL, "\n", ROUND], "a"),
        (["a", ("token_usage", {}), "b"], "ab"),
        (["half a w", ("assistant_message", {"message": BROKE}), ROUND, "ord"], None),
        (
            ["a", ("assistant_message", {"message": {"content": "a"}}), ROUND, "b"],
            "a\n\nb",
        ),
    ],
)
def test_a_paragraph_stands_between_messages_only(pieces, whole):
    said = SpokenText()
    came = ""
    for piece in pieces:
        if isinstance(piece, str):
            came += said.add(piece)
        else:
            said.note(*piece)
    assert said.text == came == (whole or "half a word")


JOINED = ("wire_inbound", {})


@pytest.mark.parametrize(
    ("pieces", "reply"),
    [
        (["I ask.", TOOL, ROUND, "Yes."], "I ask.\n\nYes."),
        (["I ask.", TOOL, JOINED, ROUND, "Seven."], "Seven."),
        (["Seven.", ("background_result", {}), ROUND, "\n"], "Seven."),
        (["I ask.", ("user_input_injected", {}), ROUND, "Yes."], "I ask.\n\nYes."),
        ([JOINED, ROUND, "a"], "a"),
        (
            ["Sev", ("assistant_message", {"message": BROKE}), JOINED, ROUND, "en."],
            "Seven.",
        ),
        (
            ["I write.", ("assistant_message", {"message": CUT}), JOINED, ROUND, "a"],
            "a",
        ),
    ],
)
def test_the_last_reply_answers_what_joined_last(pieces, reply):
    said = SpokenText()
    for piece in pieces:
        said.add(piece) if isinstance(piece, str) else said.note(*piece)
    assert said.reply == reply
