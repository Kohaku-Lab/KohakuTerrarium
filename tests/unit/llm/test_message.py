"""Messages and their parts: what is written of them and read again."""

from copy import deepcopy

import pytest

from kohakuterrarium.llm.message import (
    AssistantMessage,
    FilePart,
    ImagePart,
    Message,
    SystemMessage,
    TextPart,
    ToolMessage,
    UserMessage,
    coalesce_user_contents,
    content_display_text,
    content_part_from_dict,
    content_parts_to_dicts,
    create_message,
    dicts_to_messages,
    join_user_contents,
    make_multimodal_content,
    messages_to_dicts,
    normalize_content_parts,
)

IMAGE = ImagePart(url="u")
A, B = TextPart(text="a"), TextPart(text="b")
GAP = {"type": "text", "text": "\n\n"}
FILE = {
    "path": "/a/b.txt",
    "name": "b.txt",
    "content": "data",
    "mime": "text/plain",
    "data_base64": None,
    "encoding": "utf-8",
    "is_inline": True,
}


@pytest.mark.parametrize(
    "part, written",
    [
        (A, {"type": "text", "text": "a"}),
        (IMAGE, {"type": "image_url", "image_url": {"url": "u", "detail": "low"}}),
        (
            ImagePart("u", "high", source_type="attachment", source_name="cat.png"),
            {
                "type": "image_url",
                "image_url": {"url": "u", "detail": "high"},
                "meta": {"source_type": "attachment", "source_name": "cat.png"},
            },
        ),
        (FilePart(**FILE), {"type": "file", "file": FILE}),
    ],
)
def test_a_part(part, written):
    assert part.to_dict() == written
    assert content_part_from_dict(written) == part
    assert normalize_content_parts([part, written, {"type": "bogus"}]) == [part, part]
    assert content_parts_to_dicts([part, written]) == [written, written]


def test_what_is_no_part():
    for data in ({"type": "video", "url": "x"}, {"text": "no type"}):
        assert content_part_from_dict(data) is None
    assert content_part_from_dict({"type": "image_url", "image_url": {}}).url == ""
    assert normalize_content_parts(None) is None
    assert normalize_content_parts("plain") == "plain"


def test_a_picture_keeps_what_else_was_noted_about_it():
    noted = {"source_name": "old.png", "source_type": "attachment", "custom": "keep"}
    raw = {"type": "image_url", "image_url": {"url": "u"}, "meta": noted}
    part = content_part_from_dict(raw)
    part.source_name = part.source_type = None
    meta = part.to_dict()["meta"]
    assert meta == {"source_name": None, "source_type": None, "custom": "keep"}
    assert raw["meta"]["source_name"] == "old.png"


@pytest.mark.parametrize(
    "written",
    [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": None},
        {"role": "user", "content": [A.to_dict(), IMAGE.to_dict()]},
        {
            "role": "tool",
            "content": "out",
            "name": "bash",
            "tool_call_id": "c1",
            "tool_calls": [{"id": "c1"}],
        },
        {"role": "assistant", "content": "a", "reasoning_details": {"steps": 3}},
    ],
)
def test_a_message(written):
    message = Message.from_dict(written)
    assert message.to_dict() == written
    assert Message.from_dict({**written, "metadata": {"own": 1}}).to_dict() == written
    assert messages_to_dicts([message, written]) == [written, written]
    assert dicts_to_messages([written]) == [message]


def test_what_a_provider_adds_never_replaces_the_answer():
    added = {"content": "FAKE", "role": "system", "reasoning_content": "r"}
    message = Message(role="assistant", content="real", extra_fields=added)
    assert message.to_dict() == {
        "role": "assistant",
        "content": "real",
        "reasoning_content": "r",
    }


@pytest.mark.parametrize(
    "content, text, images",
    [("plain", "plain", []), ([A], "a", []), ([A, IMAGE, B], "a\nb", [IMAGE])],
)
def test_the_text_and_the_pictures_of_a_message(content, text, images):
    message = Message(role="user", content=content)
    assert message.get_text_content() == text
    assert message.get_images() == images
    assert message.has_images() is bool(images)
    assert message.is_multimodal() is isinstance(content, list)


@pytest.mark.parametrize(
    "role, content, kind, kept",
    [
        ("system", [A, B], SystemMessage, "a\nb"),
        ("user", [A], UserMessage, [A]),
        ("assistant", [A, B], AssistantMessage, "a\nb"),
        ("assistant", [A, IMAGE], AssistantMessage, [A, IMAGE]),
        ("tool", "out", ToolMessage, "out"),
        ("developer", "x", Message, "x"),
    ],
)
def test_a_message_made_for_a_role(role, content, kind, kept):
    made = create_message(role, content, **({"tool_call_id": "c"} if kept else {}))
    assert (type(made), made.role, made.content) == (kind, role, kept)
    if role == "tool":
        assert made.tool_call_id == "c"
        with pytest.raises(ValueError, match="tool_call_id"):
            create_message("tool", "out")


@pytest.mark.parametrize(
    "images, first, content",
    [
        (None, False, "a"),
        ([], False, "a"),
        ([IMAGE], False, [A, IMAGE]),
        ([IMAGE], True, [IMAGE, A]),
    ],
)
def test_text_with_pictures(images, first, content):
    assert make_multimodal_content("a", images, prepend_images=first) == content


@pytest.mark.parametrize(
    "contents, body, starts",
    [
        (["", "alpha", "", "beta"], "alpha\n\nbeta", [0, 0, 5, 7]),
        (
            [[A, IMAGE], "b", [IMAGE]],
            [
                *(A.to_dict(), IMAGE.to_dict(), GAP),
                *(B.to_dict(), GAP, IMAGE.to_dict()),
            ],
            [0, 3, 5],
        ),
        ([[A]], [A], [0]),
    ],
)
def test_several_messages_joined_and_where_each_begins(contents, body, starts):
    assert join_user_contents(contents) == (body, starts)
    assert coalesce_user_contents(contents) == body


@pytest.mark.parametrize(
    "content, shown",
    [
        ("hello", "hello"),
        (None, ""),
        ([], ""),
        ([TextPart(text=""), A, IMAGE, B], "a\n[image]\nb"),
        ([ImagePart("u", source_type="sticker")], "[sticker]"),
        (
            [ImagePart("u", source_type="attachment", source_name="cat.png")],
            "[attachment: cat.png]",
        ),
        ([FilePart(**FILE)], "[file: b.txt]"),
        ([{"type": "mystery", "payload": "x"}], ""),
    ],
)
def test_the_line_shown_for_a_content(content, shown):
    assert content_display_text(content) == shown
    if isinstance(content, list):
        assert content_display_text(content_parts_to_dicts(content)) == shown


class TestDeepCopy:
    def test_nothing_of_it_is_shared(self):
        shared = {"ids": [1]}
        message = Message(
            role="assistant",
            content=[TextPart(text="hi")],
            tool_calls=[{"id": "c1", "function": {"arguments": "{}"}}],
            metadata={"a": shared, "b": shared},
            extra_fields={"signature": ["x"]},
        )
        message.unlisted = [1]
        copied = deepcopy(message)
        assert copied == message
        assert copied.unlisted == [1]
        copied.content[0].text = "changed"
        copied.tool_calls[0]["function"]["arguments"] = "changed"
        copied.metadata["a"]["ids"].append(2)
        copied.extra_fields["signature"].append("y")
        copied.unlisted.append(2)
        assert message.content[0].text == "hi"
        assert message.tool_calls[0]["function"]["arguments"] == "{}"
        assert shared == {"ids": [1]}
        assert message.extra_fields == {"signature": ["x"]}
        assert message.unlisted == [1]
        assert copied.metadata["a"] is copied.metadata["b"]

    def test_other_values_in_it(self):
        class Tagged(dict):
            pass

        kept = {"tagged": Tagged(ids=[1]), "pair": ([1], "x"), "items": []}
        kept["items"].append(kept)
        copied = deepcopy(Message(role="user", content="hi", metadata=kept)).metadata
        assert copied is not kept and copied["items"][0] is copied
        assert type(copied["tagged"]) is Tagged
        copied["tagged"]["ids"].append(2)
        copied["pair"][0].append(2)
        assert (kept["tagged"], kept["pair"]) == ({"ids": [1]}, ([1], "x"))

    def test_one_listed_twice_is_copied_once(self):
        message = UserMessage(content="hi")
        first, second = deepcopy([message, message])
        assert first is second and first is not message
        assert type(first) is UserMessage
