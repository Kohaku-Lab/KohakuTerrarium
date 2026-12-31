"""``llm/anthropic/format.py``: KT messages, answers and usage in the Messages API shape."""

import re
from copy import deepcopy
from types import SimpleNamespace

import pytest

from kohakuterrarium.errors import MediaReferenceError
from kohakuterrarium.llm.anthropic.format import (
    KT_CONTENT_KEY,
    anthropic_tools,
    apply_delta,
    block_to_dict,
    cache_marker,
    content_text,
    looks_like_bearer_endpoint,
    mark_last_cacheable_block,
    mark_tail_cache,
    merge_usage,
    normalise_started_block,
    ordered_blocks,
    prepare_messages,
    tool_calls_from_blocks,
    usage_to_dict,
    user_content,
)
from kohakuterrarium.llm.base import ToolSchema
from kohakuterrarium.llm.media.reference import session_media_scope

URL = "https://example.invalid/synthetic.png"
IMAGE = {"type": "image_url", "image_url": {"url": URL}}
SENT_IMAGE = {"type": "image", "source": {"type": "url", "url": URL}}


def text(words):
    return {"type": "text", "text": words}


def system(content):
    return {"role": "system", "content": content}


def user(content):
    return {"role": "user", "content": content}


def assistant(content, *calls, **fields):
    message = {"role": "assistant", "content": content, **fields}
    if calls:
        message["tool_calls"] = [
            {"id": name, "function": {"name": name, "arguments": arguments}}
            for name, arguments in calls
        ]
    return message


def tool(name, content):
    return {"role": "tool", "tool_call_id": name, "content": content}


def use(name, arguments=None):
    return {"type": "tool_use", "id": name, "name": name, "input": arguments or {}}


def result(name, content):
    return {"type": "tool_result", "tool_use_id": name, "content": content}


READ, GREP = ("read", "{}"), ("grep", "{}")
THOUGHT = {"type": "thinking", "thinking": " signed thought ", "signature": "sig"}
HIDDEN_THOUGHT = {"type": "redacted_thinking", "data": "opaque"}

# What KT holds -> the system text and the messages that are sent.
SENT = {
    "system texts are joined and leave the messages": (
        [system("be terse"), user("hi"), system(""), system("be kind")],
        "be terse\n\nbe kind",
        [user("hi")],
    ),
    "white space around words is kept": (
        [user("  run it\n"), assistant("  done\n")],
        "",
        [user("  run it\n"), assistant([text("  done\n")])],
    ),
    "a blank answer keeps its call and an empty result": (
        [assistant("\n\n", READ), assistant("\n\n"), tool("read", "")],
        "",
        [assistant([use("read")]), user([result("read", "")])],
    ),
    "words come before the call": (
        [assistant("I look", ("bash", '{"cmd": "ls"}')), tool("bash", "a")],
        "",
        [
            assistant([text("I look"), use("bash", {"cmd": "ls"})]),
            user([result("bash", "a")]),
        ],
    ),
    "results in a row are one message": (
        [assistant("", READ, GREP), tool("read", "a"), tool("grep", "b")],
        "",
        [
            assistant([use("read"), use("grep")]),
            user([result("read", "a"), result("grep", "b")]),
        ],
    ),
    "a result stands before the words the user said meanwhile": (
        [assistant("", READ), user("and?"), tool("read", "a")],
        "",
        [assistant([use("read")]), user([result("read", "a")]), user("and?")],
    ),
    "native blocks are sent as they came, but for blank text": (
        [
            assistant(
                "\n\n",
                READ,
                **{
                    KT_CONTENT_KEY: [
                        {**text("\n\n"), "cache_control": {"type": "ephemeral"}},
                        THOUGHT,
                        HIDDEN_THOUGHT,
                        text("  words\n"),
                        use("read"),
                    ]
                },
            ),
            tool("read", "a"),
        ],
        "",
        [
            assistant([THOUGHT, HIDDEN_THOUGHT, text("  words\n"), use("read")]),
            user([result("read", "a")]),
        ],
    ),
    "a native call that KT no longer holds is not sent": (
        [
            assistant("", READ, **{KT_CONTENT_KEY: [use("read"), use("stale")]}),
            tool("read", "a"),
        ],
        "",
        [assistant([use("read")]), user([result("read", "a")])],
    ),
    "native blocks without any call that KT holds": (
        [assistant("", **{KT_CONTENT_KEY: [text("I look"), use("stale")]})],
        "",
        [assistant([text("I look")])],
    ),
    "a blank native block does not hide the call": (
        [
            assistant("\n\n", READ, **{KT_CONTENT_KEY: [text("")]}),
            tool("read", "a"),
        ],
        "",
        [assistant([use("read")]), user([result("read", "a")])],
    ),
    "images of a result stay in the result": (
        [assistant("", READ), tool("read", [text(" \n"), text("shot.png"), IMAGE])],
        "",
        [
            assistant([use("read")]),
            user([result("read", [text("shot.png"), SENT_IMAGE])]),
        ],
    ),
    "an image of a result given by its bare address": (
        [
            assistant("", READ),
            tool("read", [{"type": "image_url", "image_url": URL}]),
        ],
        "",
        [assistant([use("read")]), user([result("read", [SENT_IMAGE])])],
    ),
}


@pytest.mark.parametrize("case", SENT)
def test_messages_are_sent_as_the_api_wants_them(case):
    held, instructions, body = SENT[case]
    before = deepcopy(held)
    assert prepare_messages(held) == (instructions, body)
    assert held == before


@pytest.mark.parametrize("role", ["system", "user", "assistant"])
@pytest.mark.parametrize("blank", ["", " \t\r\n", [text("\n\n")]])
def test_blank_messages_are_left_out(role, blank):
    assert prepare_messages([{"role": role, "content": blank}]) == ("", [])


def data_image(kind, data):
    return {
        "type": "image",
        "source": {"type": "base64", "media_type": kind, "data": data},
    }


@pytest.mark.parametrize(
    ("held", "sent"),
    [
        ("hello", "hello"),
        (None, ""),
        (123, "123"),
        ([{"type": "unknown"}], ""),
        (["raw", text("kept")], [text("kept")]),
        ([IMAGE], [SENT_IMAGE]),
        (
            [
                text("\n\n"),
                {
                    "type": "image_url",
                    "image_url": {"url": "data:image/png;base64,QUJD"},
                },
                text("  keep\n"),
            ],
            [data_image("image/png", "QUJD"), text("  keep\n")],
        ),
        (
            [{"type": "image_url", "image_url": {"url": "ftp://x"}}],
            [text("[image omitted: unsupported image URL]")],
        ),
        (
            [{"type": "file", "file": {"name": "a.txt", "content": "body"}}],
            [text("[file: a.txt]\nbody")],
        ),
        (
            [{"type": "file", "file": {"path": "/p/x"}}],
            [text("[file omitted: /p/x]")],
        ),
    ],
)
def test_what_a_user_sends(held, sent):
    assert user_content(held) == sent


@pytest.mark.parametrize("shape", ["nested", "shorthand", "file"])
def test_a_local_image_is_read_from_the_open_session_or_is_an_error(tmp_path, shape):
    session = tmp_path / "explicit" / "own.kohakutr"
    picture = session.with_suffix(".artifacts") / "pic.png"
    picture.parent.mkdir(parents=True)
    picture.write_bytes(b"PNG")
    served = "/api/sessions/own/artifacts/pic.png"
    reference = {
        "nested": {"image_url": {"url": served}},
        "shorthand": {"image_url": served},
        "file": {"url": picture.as_uri()},
    }[shape]
    message = [{"type": "image_url", **reference}]
    with session_media_scope(session):
        assert user_content(message) == [data_image("image/png", "UE5H")]
        picture.unlink()
        with pytest.raises(MediaReferenceError):
            user_content(message)


def test_an_answer_of_pictures_alone_is_named():
    parts = [{"type": "image_url"}, {"type": "file"}, "raw"]
    assert "message" in content_text(parts) and "1 image" in content_text(parts)
    assert "assistant" in content_text(parts, assistant=True)
    assert content_text([*parts, text("a"), text("b")]) == "a\nb"


@pytest.mark.parametrize(
    ("arguments", "sent"),
    [
        ('{"a": 1}', {"a": 1}),
        ({"a": 1}, {"a": 1}),
        ("not json", {"_raw": "not json"}),
        ("[1, 2]", {"value": [1, 2]}),
        ("", {}),
        (42, {}),
    ],
)
def test_arguments_of_a_call_are_always_an_object(arguments, sent):
    _, body = prepare_messages([assistant("", ("read", arguments))])
    assert body[0]["content"] == [use("read", sent)]


def test_tools_carry_their_schema():
    schema = {"type": "object", "properties": {"cmd": {"type": "string"}}}
    tools = [ToolSchema("bash", "run", schema), ToolSchema("ping", "d", {})]
    assert anthropic_tools(tools) == [
        {"name": "bash", "description": "run", "input_schema": schema},
        {
            "name": "ping",
            "description": "d",
            "input_schema": {"type": "object", "properties": {}},
        },
    ]


@pytest.mark.parametrize(
    ("url", "bearer"),
    [
        ("https://api.minimax.io/v1", True),
        ("https://api.minimaxi.com", True),
        ("https://api.anthropic.com", False),
        ("", False),
    ],
)
def test_endpoints_that_take_the_key_as_bearer(url, bearer):
    assert looks_like_bearer_endpoint(url) is bearer


class _Dumped:
    """An SDK object of an old pydantic, which takes no arguments when dumped."""

    def model_dump(self, *args, **kwargs):
        if kwargs:
            raise TypeError("no arguments")
        return text("x")


class _Slotted:
    __slots__ = ("type", "text")

    def __init__(self):
        self.type, self.text = "text", "x"


@pytest.mark.parametrize(
    "block",
    [
        {**text("x"), "citations": None},
        SimpleNamespace(type="text", text="x", citations=None),
        _Dumped(),
        _Slotted(),
    ],
)
def test_a_block_of_any_sdk_becomes_a_dict(block):
    assert block_to_dict(block) == text("x")


def test_streamed_blocks_are_put_together_in_their_order():
    def delta(kind, **fields):
        return SimpleNamespace(type=kind, **fields)

    blocks = {
        3: {"text": "no type"},
        2: normalise_started_block({"type": "tool_use", "id": "c", "name": "bash"}),
        1: normalise_started_block({"type": "text"}),
        0: normalise_started_block({"type": "thinking"}),
    }
    shown = [
        apply_delta(blocks[index], piece)
        for index, piece in [
            (0, delta("thinking_delta", thinking="rea")),
            (0, delta("thinking_delta", thinking="son")),
            (0, delta("signature_delta", signature="sig")),
            (1, delta("text_delta", text="he")),
            (1, delta("text_delta", text="llo")),
            (2, delta("input_json_delta", partial_json='{"a"')),
            (2, delta("input_json_delta", partial_json=": 1}")),
        ]
    ]
    assert shown == ["", "", "", "he", "llo", "", ""]
    finished = ordered_blocks(blocks)
    assert finished == [
        {"type": "thinking", "thinking": "reason", "signature": "sig"},
        text("hello"),
        {"type": "tool_use", "id": "c", "name": "bash", "input": {"a": 1}},
    ]
    [call] = tool_calls_from_blocks(finished)
    assert (call.id, call.name, call.arguments) == ("c", "bash", '{"a": 1}')


def test_cached_tokens_count_as_part_of_the_prompt():
    usage = SimpleNamespace(
        input_tokens=10,
        output_tokens=5,
        cache_creation_input_tokens=3,
        cache_read_input_tokens=2,
    )
    counted = {
        "prompt_tokens": 15,
        "completion_tokens": 5,
        "total_tokens": 20,
        "cache_creation_input_tokens": 3,
        "cache_read_input_tokens": 2,
        "cached_tokens": 2,
        "input_tokens": 10,
        "output_tokens": 5,
    }
    assert usage_to_dict(usage) == counted
    assert usage_to_dict(None) == {}
    started = merge_usage({}, {**vars(usage), "output_tokens": 0})
    assert merge_usage(started, SimpleNamespace(output_tokens=5)) == counted
    assert merge_usage(counted, None) == counted
    assert "cached_tokens" not in usage_to_dict(SimpleNamespace(input_tokens=1))


FIVE_MINUTES = {"type": "ephemeral"}
HOUR = {"type": "ephemeral", "ttl": "1h"}


@pytest.mark.parametrize(
    ("lifetime", "mark"), [(None, FIVE_MINUTES), ("5m", FIVE_MINUTES), ("1h", HOUR)]
)
def test_the_last_messages_and_blocks_are_marked_for_the_cache(lifetime, mark):
    messages = [
        user("u1"),
        assistant([text("a"), text("b"), dict(SENT_IMAGE)]),
        user([result("read", "x")]),
        user([dict(SENT_IMAGE)]),
        assistant("a2"),
    ]
    before = deepcopy(messages)
    assert mark_tail_cache(messages, 4, lifetime) == [
        user("u1"),
        assistant([text("a"), {**text("b"), "cache_control": mark}, SENT_IMAGE]),
        user([{**result("read", "x"), "cache_control": mark}]),
        user([SENT_IMAGE]),
        assistant([{**text("a2"), "cache_control": mark}]),
    ]
    assert messages == before
    assert mark_tail_cache(messages, 0, lifetime) == before
    assert mark_last_cacheable_block([SENT_IMAGE]) is False


@pytest.mark.parametrize("lifetime", ["2h", "60m", "", 3600, True])
def test_an_unknown_lifetime_is_refused(lifetime):
    with pytest.raises(ValueError, match=re.escape("5m, 1h")):
        cache_marker(lifetime)


def test_only_what_the_model_has_not_answered_needs_its_pictures(tmp_path):
    gone = {"type": "image_url", "image_url": {"url": (tmp_path / "a.png").as_uri()}}
    history = [
        user([text("look"), gone]),
        assistant("", ("c1", "{}")),
        tool("c1", [text("read"), gone]),
        assistant("seen"),
    ]
    _, body = prepare_messages([*history, user("go on")])
    [result] = body[2]["content"]
    for parts in (body[0]["content"], result["content"]):
        assert [part["type"] for part in parts] == ["text", "text"]
        assert "a.png" in parts[1]["text"]
    with pytest.raises(MediaReferenceError):
        prepare_messages([*history, user([gone])])
