"""Unit tests for :mod:`kohakuterrarium.core.compact.text`."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.core.compact.text import (
    _SLICE,
    extract_message_text,
    format_messages_for_summary,
    summary_input,
    summary_prompt,
    what_follows,
)
from kohakuterrarium.core.conversation.context_snapshot import capture_context
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.llm.message import ImagePart, TextPart, create_message


def test_summary_input_shows_the_notes_the_model_read():
    noted = create_message(
        "user", "one two", metadata={"slips": [[0, "<1>"], [4, "<2>"]]}
    )
    assert extract_message_text(noted) == "one two"
    assert format_messages_for_summary([noted, create_message("user", "plain")]) == (
        "[user]: <1>one <2>two\n\n[user]: plain"
    )


def test_noted_image_is_not_summarized_as_an_empty_message():
    slips = {"slips": [[0, "<1>"], [1, "<2>"]]}
    content = [ImagePart(url="u"), TextPart(text="two")]
    noted = create_message("user", content, metadata=slips)
    assert format_messages_for_summary([noted]) == "[user]: <1>\n[image]\n<2>\ntwo"
    assert format_messages_for_summary([create_message("user", content)]) == (
        "[user]: two"
    )


@pytest.mark.parametrize(
    ("content", "text"),
    [
        ([TextPart(text="a"), TextPart(text=""), TextPart(text="b")], "a b"),
        ([{"type": "text", "text": "from the web"}], "from the web"),
        ([{"type": "text", "content": "other key"}], "other key"),
        ([{"type": "text", "text": None}], ""),
        ([TextPart(text="part"), {"text": "dict"}], "part dict"),
        (None, ""),
    ],
)
def test_the_text_of_a_message_is_found_in_every_shape(content, text):
    """Else a summary says that the user asked for nothing."""
    assert extract_message_text(SimpleNamespace(content=content)) == text


def test_summary_input_reads_as_one_conversion_of_all_messages():
    # The leading message puts slice borders between a tool call and its result.
    conversation = Conversation()
    conversation.append("user", "first")
    for index in range(_SLICE * 2 + 5):
        silent = _SLICE + 8 <= index < _SLICE * 2 - 8
        match index % 4:
            case 0:
                conversation.append("user", "" if silent else f"u{index}")
            case 1:
                parts = [{"type": "text", "text": f"p{index}"}, {"type": "text"}]
                conversation.append("user", "" if silent else parts)
            case 2:
                call = {
                    "id": f"c{index}",
                    "type": "function",
                    "function": {"name": "read", "arguments": "{}"},
                }
                conversation.append("assistant", "", tool_calls=[call])
            case _:
                text = "" if silent else f"t{index}" * 200
                conversation.append("tool", text, tool_call_id=f"c{index - 1}")
    whole = capture_context(conversation, provider_safe=False).conversation()
    text = summary_input(conversation.get_messages())
    assert text == format_messages_for_summary(whole.get_messages())
    assert text.startswith(
        "[user]: first\n\n[user]: u0\n\n[user]: p1\n\n[tool read]: t3"
    )
    assert summary_input([]) == ""


def test_the_summary_prompt_names_the_room_and_keeps_the_facts_of_the_one_before():
    """What is cut off, or left in a summary that is deleted then, is lost."""
    small, large = summary_prompt(2_000), summary_prompt(16_000)
    assert "700 words" in small and "5600 words" in large
    assert "Carry every fact in it over with its exact value" in small
    assert "Never point to it" in small


def test_a_summary_reads_the_beginning_and_the_end_of_a_long_tool_result():
    text = "FIRST" + "x" * 100_000 + "LAST"
    message = create_message("tool", text, tool_call_id="1")
    short = format_messages_for_summary([message])
    assert short.startswith("[tool]: FIRSTx") and "xLAST\n" in short
    assert f"({len(text)} chars total)" in short and len(short) < 600
    whole = create_message("tool", "y" * 500, tool_call_id="1")
    assert format_messages_for_summary([whole]) == "[tool]: " + "y" * 500


def test_what_follows_shows_the_first_messages_that_stay():
    text = what_follows(
        [
            create_message("assistant", "The firmware\nis 9.12.0."),
            create_message("assistant", "x" * 1000),
            create_message("assistant", "far away"),
        ]
    )
    assert "conversation goes on" in text
    assert "[assistant]: The firmware is 9.12.0." in text
    assert "x" * 300 + "..." in text and "x" * 301 not in text
    assert "far away" not in text


def test_what_follows_shows_nothing_of_the_next_turn():
    answer = create_message("assistant", "ANSWER")
    text = what_follows([answer, create_message("user", "NEXT-TURN"), answer])
    assert text.count("ANSWER") == 1 and "NEXT-TURN" not in text
    later = what_follows([create_message("user", "NEXT-TURN"), answer])
    assert "conversation goes on" in later
    assert "ANSWER" not in later and "NEXT-TURN" not in later


def test_what_follows_says_nothing_of_a_tool_result_or_an_empty_message():
    call = create_message("assistant", "", tool_calls=[{"id": "1"}])
    result = create_message("tool", "RAW", tool_call_id="1")
    text = what_follows([call, result])
    assert "conversation goes on" in text
    assert "RAW" not in text and "They begin" not in text
    assert what_follows([]) == ""
