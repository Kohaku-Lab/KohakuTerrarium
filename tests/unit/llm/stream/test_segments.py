"""``llm/stream/segments.py``: the parts of an answer in the order they came."""

import pytest

from kohakuterrarium.llm.stream.segments import (
    KT_ASSISTANT_SEGMENTS,
    TurnSegmentsBuilder,
    inject_anthropic_segments,
)

CONTENT, DETAILS = "reasoning_content", "reasoning_details"


def thought(text, source=CONTENT, **fields):
    return {"type": "reasoning", "source": source, **fields, "text": text}


def words(text):
    return {"type": "text", "text": text}


def call(name):
    return {"type": "tool_call_ref", "call_id": name}


def added(parts):
    builder = TurnSegmentsBuilder()
    for part in parts:
        match part["type"]:
            case "text":
                builder.append_text(part["text"])
            case "tool_call_ref":
                builder.append_tool_call_ref(part["call_id"])
            case _:
                fields = {k: v for k, v in part.items() if k not in ("type", "text")}
                builder.append_reasoning(part["text"], **fields)
    return builder


MIXED = [thought("think 1"), words("a"), call("c1"), thought("think 2"), call("c2")]


@pytest.mark.parametrize(
    ("parts", "kept"),
    [
        (MIXED, MIXED),
        ([thought("think "), thought("hard")], [thought("think hard")]),
        # A server that writes the same thought in two forms at once.
        (
            [
                thought("He"),
                thought("He", DETAILS, key="0:t"),
                thought("llo"),
                thought("llo", DETAILS, key="0:t"),
                words("hi"),
            ],
            [thought("Hello"), thought("Hello", DETAILS, key="0:t"), words("hi")],
        ),
        (
            [
                thought("one", DETAILS, key="0:t"),
                thought("two", DETAILS, key="1:t"),
                thought("!", DETAILS, key="0:t"),
            ],
            [thought("one!", DETAILS, key="0:t"), thought("two", DETAILS, key="1:t")],
        ),
        (
            [
                thought("a", DETAILS, key="0:t"),
                thought("b"),
                thought("", DETAILS, key="0:t", signature="sig"),
            ],
            [thought("a", DETAILS, key="0:t", signature="sig"), thought("b")],
        ),
    ],
)
def test_pieces_of_one_thought_are_joined_until_something_else_comes(parts, kept):
    assert added(parts).as_list() == kept


def test_an_answer_of_words_alone_needs_no_order():
    assert added([words("answer")]).inject_into({}) == {}
    fields = added(MIXED).inject_into({CONTENT: "think 1"})
    assert fields == {CONTENT: "think 1", KT_ASSISTANT_SEGMENTS: MIXED}


def test_what_is_known_only_later_is_put_in_its_place():
    builder = TurnSegmentsBuilder()
    builder.append_tool_call_ref("", index=0)
    builder.append_reasoning("partial", source="responses_text", key="item_1")
    builder.append_text("answer")
    builder.finalize_tool_call_refs({0: {"id": "c1", "name": "", "arguments": ""}})
    builder.replace_reasoning("complete", source="responses_text", key="item_1")
    whole = thought("complete", "responses_text", key="item_1")
    assert builder.as_list() == [call("c1"), words("answer"), whole]


def test_the_blocks_of_anthropic():
    blocks = [
        {"type": "thinking", "thinking": "think 1", "signature": "sig1"},
        {"type": "text", "text": "answer 1"},
        {"type": "tool_use", "id": "c1"},
        {"type": "thinking", "thinking": "think 2"},
    ]
    source = "anthropic_thinking"
    assert inject_anthropic_segments({}, blocks)[KT_ASSISTANT_SEGMENTS] == [
        thought("think 1", source, signature="sig1"),
        words("answer 1"),
        call("c1"),
        thought("think 2", source),
    ]
    assert inject_anthropic_segments({}, [{"type": "text", "text": "hi"}]) == {}
