"""Unit tests for :mod:`kohakuterrarium.core.compact.text`.

This helper was the site of a real production bug — user messages
built from web POSTs (``list[dict]`` content) were silently dropped
from the compact-summary input, producing summaries that claimed
"no user instructions" when the conversation was full of them.
Every supported content shape MUST extract its text.
"""

from types import SimpleNamespace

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


class TestStringContent:
    def test_plain_string_returned_verbatim(self):
        msg = SimpleNamespace(content="hello")
        assert extract_message_text(msg) == "hello"

    def test_empty_string(self):
        msg = SimpleNamespace(content="")
        assert extract_message_text(msg) == ""


class TestListOfContentParts:
    def test_framework_textpart(self):
        # Framework TextPart-style: object with ``.text``.
        part = SimpleNamespace(text="alpha")
        msg = SimpleNamespace(content=[part])
        assert extract_message_text(msg) == "alpha"

    def test_multiple_textparts_joined_with_spaces(self):
        msg = SimpleNamespace(
            content=[SimpleNamespace(text="hello"), SimpleNamespace(text="world")]
        )
        assert extract_message_text(msg) == "hello world"

    def test_part_with_empty_text_excluded(self):
        # A part with empty text → no chunk added (joined with space
        # otherwise leaves dangling spaces).
        msg = SimpleNamespace(
            content=[
                SimpleNamespace(text="hello"),
                SimpleNamespace(text=""),
                SimpleNamespace(text="world"),
            ]
        )
        assert extract_message_text(msg) == "hello world"

    def test_part_with_none_text_excluded(self):
        msg = SimpleNamespace(
            content=[
                SimpleNamespace(text="hello"),
                SimpleNamespace(text=None),
            ]
        )
        # ``None`` is coerced to "" by the `or ""` branch → falsy → skipped.
        assert extract_message_text(msg) == "hello"

    def test_part_without_text_attr_excluded(self):
        # ImagePart / AudioPart have no ``.text``; the function skips
        # them — they have nothing to feed a text summariser.
        class _ImagePart:
            url = "..."

        msg = SimpleNamespace(content=[SimpleNamespace(text="hi"), _ImagePart()])
        assert extract_message_text(msg) == "hi"


class TestListOfDictParts:
    def test_dict_with_text_key(self):
        # The regression case: raw web POST shape.
        msg = SimpleNamespace(content=[{"type": "text", "text": "user said this"}])
        assert extract_message_text(msg) == "user said this"

    def test_dict_with_content_key_fallback(self):
        # Some providers emit ``content`` instead of ``text``.
        msg = SimpleNamespace(content=[{"type": "text", "content": "alt key"}])
        assert extract_message_text(msg) == "alt key"

    def test_dict_text_takes_precedence_over_content(self):
        msg = SimpleNamespace(content=[{"text": "primary", "content": "secondary"}])
        assert extract_message_text(msg) == "primary"

    def test_dict_non_string_text_ignored(self):
        # Defensive: ``text: null`` shouldn't crash.
        msg = SimpleNamespace(content=[{"type": "text", "text": None}])
        assert extract_message_text(msg) == ""

    def test_dict_without_text_or_content(self):
        # An image-part dict has no text/content → skipped.
        msg = SimpleNamespace(
            content=[{"type": "image_url", "image_url": {"url": "x"}}]
        )
        assert extract_message_text(msg) == ""

    def test_mixed_textparts_and_dicts_in_one_list(self):
        msg = SimpleNamespace(
            content=[
                SimpleNamespace(text="from-part"),
                {"text": "from-dict"},
            ]
        )
        assert extract_message_text(msg) == "from-part from-dict"


class TestEdgeCases:
    def test_message_without_content_attribute_returns_empty(self):
        msg = SimpleNamespace()
        assert extract_message_text(msg) == ""

    def test_content_is_none(self):
        msg = SimpleNamespace(content=None)
        # None matches neither str nor list → empty.
        assert extract_message_text(msg) == ""

    def test_content_is_unknown_type(self):
        # Defensive — int, bool, etc. all fall through to "".
        msg = SimpleNamespace(content=42)
        assert extract_message_text(msg) == ""

    def test_empty_list(self):
        msg = SimpleNamespace(content=[])
        assert extract_message_text(msg) == ""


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
    assert text.startswith("[user]: first\n\n[user]: u0\n\n[user]: p1\n\n[tool]: t3")
    assert summary_input([]) == ""


def test_the_summary_prompt_names_the_room_and_keeps_the_facts_of_the_one_before():
    small, large = summary_prompt(2_000), summary_prompt(16_000)
    assert "Stay below 700 words" in small and "Stay below 5600 words" in large
    for text in (small, large):
        assert "Carry every fact in it over with its exact value" in text
        assert "Never point to it" in text
        assert "merge its information" not in text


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
