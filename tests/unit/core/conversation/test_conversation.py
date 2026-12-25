"""Unit tests for :mod:`kohakuterrarium.core.conversation.conversation`."""

import json
from copy import deepcopy

import pytest

from kohakuterrarium.errors import ConversationSealedError
from kohakuterrarium.core.conversation.conversation import (
    Conversation,
    ConversationConfig,
)
from kohakuterrarium.core.conversation.mend import is_empty_content
from kohakuterrarium.llm.message import (
    FilePart,
    ImagePart,
    TextPart,
    changed,
    saved_message,
)

# ── private helpers ──────────────────────────────────────────────


def _call(name: str) -> dict:
    function = {"name": "read", "arguments": "{}"}
    return {"id": name, "type": "function", "function": function}


def test_legacy_tool_labels_are_repaired_without_changing_snapshot_context():
    conv = Conversation()
    original_call = {
        "id": "call_original",
        "type": "function",
        "function": {"name": "web_search[abc123]", "arguments": '{"q":"exact"}'},
    }
    conv.append("system", "compressed summary")
    conv.append(
        "assistant",
        "before",
        tool_calls=[original_call],
        extra_fields={"reasoning_content": "preserved"},
    )
    conv.append(
        "tool", "result", tool_call_id="call_original", name="web_search[abc123]"
    )
    wire = conv.to_messages()
    assert wire[0]["content"] == "compressed summary"
    assert wire[1]["tool_calls"][0]["function"]["name"] == "web_search"
    assert wire[1]["tool_calls"][0]["id"] == "call_original"
    assert wire[1]["reasoning_content"] == "preserved"
    assert wire[2]["name"] == "web_search"
    assert wire[2]["tool_call_id"] == "call_original"
    assert original_call["function"]["name"] == "web_search[abc123]"
    assert conv.snapshot_messages() == wire


@pytest.mark.parametrize("role", ["user", "assistant", "tool"])
def test_raw_parts_enter_runtime_with_order_and_identity(role):
    parts = [
        TextPart(text="before").to_dict(),
        ImagePart(url="data:image/png;base64,QUJD", source_name="pic.png").to_dict(),
        FilePart(
            name="notes.bin",
            data_base64="AQID",
            mime="application/octet-stream",
            encoding="base64",
            is_inline=True,
        ).to_dict(),
        TextPart(text="after").to_dict(),
    ]
    original = deepcopy(parts)
    metadata = {"event_id": 9, "turn_index": 2, "branch_id": 3}
    extras = {"reasoning_content": "provider state"}
    conv = Conversation()
    if role == "tool":
        conv.append("assistant", "", tool_calls=[_call("call_x")])
    msg = conv.append(
        role,
        parts,
        metadata=metadata,
        extra_fields=extras,
        **({"tool_call_id": "call_x"} if role == "tool" else {}),
    )
    assert msg.get_text_content() == "before\nafter"
    assert msg.has_images()
    assert [type(p) for p in msg.content] == [TextPart, ImagePart, FilePart, TextPart]
    assert msg.content[2].data_base64 == "AQID"
    assert conv.get_image_count() == 1
    assert conv.get_context_length() == len("beforeafter")
    saved = conv.snapshot_messages()[-1]
    assert saved["content"] == original
    assert saved["metadata"] == metadata
    assert saved["reasoning_content"] == "provider state"
    assert "metadata" not in conv.to_messages()[-1]
    assert parts == original


def test_raw_part_extension_fields_survive_runtime_round_trip():
    parts = [
        {"type": "text", "text": "caption", "vendor": {"id": 7}},
        {
            "type": "image_url",
            "image_url": {
                "url": "data:image/png;base64,QUJD",
                "detail": "high",
                "extension": {"v": 1},
            },
            "meta": {"source_name": "x.png", "custom": {"caption": "persist"}},
            "vendor": "opaque",
        },
        {
            "type": "file",
            "file": {
                **FilePart(name="x.txt", content="X").to_dict()["file"],
                "extension": {"v": 2},
            },
            "meta": {"id": "file-origin"},
        },
    ]
    original = deepcopy(parts)
    conv = Conversation()
    msg = conv.append("user", parts)
    saved = conv.snapshot_messages()[0]["content"]
    for expected, actual in zip(original, saved):
        assert all(actual[k] == v for k, v in expected.items())
    moved = changed(msg.content[1], url="https://changed")
    conv.change(msg, content=[msg.content[0], moved, msg.content[2]])
    wire = conv.to_messages()[0]["content"]
    assert wire[1]["image_url"]["url"] == "https://changed"
    assert wire[1]["image_url"]["extension"] == {"v": 1}
    assert wire[1]["meta"]["custom"] == {"caption": "persist"}
    wire[1]["meta"]["custom"]["caption"] = "mutated"
    assert conv.to_messages()[0]["content"][1]["meta"]["custom"]["caption"] == "persist"
    assert parts == original


class TestIsEmptyContent:
    @pytest.mark.parametrize(
        "content,empty",
        [
            (None, True),
            (" \n\t", True),
            ("x", False),
            ([], True),
            ([TextPart(text="   ")], True),
            ([TextPart(text="hi")], False),
            ([ImagePart(url="x")], False),
            ([{"type": "text", "text": ""}], True),
            ([{"type": "text", "text": "hi"}], False),
            ([{"type": "image_url"}], False),
            (42, False),
        ],
    )
    def test_only_blank_text_is_empty(self, content, empty):
        assert is_empty_content(content) is empty


# ── truncation ────────────────────────────────────────────────────


class TestTruncation:

    def test_keeps_system_messages(self):
        c = Conversation(ConversationConfig(max_messages=3, keep_system=True))
        c.append("system", "sys")
        for i in range(10):
            c.append("user", f"u{i}")
        # 1 system + 2 most-recent user (limit=3).
        msgs = c.get_messages()
        assert msgs[0].role == "system"
        assert len(msgs) == 3
        assert msgs[-1].content == "u9"

    def test_no_keep_system_drops_old(self):
        c = Conversation(ConversationConfig(max_messages=2, keep_system=False))
        c.append("system", "sys")
        c.append("user", "u0")
        c.append("user", "u1")
        # Last 2 only.
        msgs = c.get_messages()
        assert [m.content for m in msgs] == ["u0", "u1"]


# ── lookups ───────────────────────────────────────────────────────


class TestLookups:

    def test_find_last_user_index_prefers_messages_of_user_turns(self):
        c = Conversation()
        c.append("user", "boot", metadata={"turn_index": 0, "branch_id": 0})
        c.append("assistant", "a")
        c.append("user", "again", metadata={"turn_index": 0, "branch_id": 0})
        assert c.find_last_user_index() == 2
        c.append("user", "u1", metadata={"turn_index": 1, "branch_id": 1})
        c.append("assistant", "a1")
        c.append("user", "boot", metadata={"turn_index": 0, "branch_id": 0})
        c.append("assistant", "a2")
        assert c.find_last_user_index() == 3


# ── truncate_from / clear ─────────────────────────────────────────


class TestTruncateFrom:

    def test_truncate_from_zero_keeps_leading_system(self):
        # Regression guard for B-fat2-api-2: truncate_from(0) must NOT
        # drop the leading system message — it rewinds to a fresh
        # conversation that still carries the system prompt. Before the
        # fix, truncate_from(0) wiped everything and a subsequent
        # get_system_prompt() returned "".
        c = Conversation()
        c.append("system", "sys")
        c.append("user", "u0")
        c.append("assistant", "a0")
        removed = c.truncate_from(0)
        assert [m.content for m in removed] == ["u0", "a0"]
        assert [m.role for m in c.get_messages()] == ["system"]
        assert c.get_system_message().content == "sys"

    def test_truncate_from_clamps_into_multiple_system_messages(self):
        # Two leading system messages: any index that would cut into
        # them is clamped to just past them.
        c = Conversation()
        c.append("system", "s0")
        c.append("system", "s1")
        c.append("user", "u0")
        removed = c.truncate_from(1)
        assert [m.content for m in removed] == ["u0"]
        assert [m.role for m in c.get_messages()] == ["system", "system"]


class TestAdoptContents:
    def test_takes_messages_and_metadata_but_keeps_identity_and_config(self):
        config = ConversationConfig(max_messages=5)
        target = Conversation(config)
        target.append("user", "old")
        source = Conversation()
        source.append("system", "sys")
        source.append("user", "new")

        target.adopt_contents(source)

        assert [m.content for m in target.get_messages()] == ["sys", "new"]
        assert target.created_at == source.created_at
        assert target.config is config
        assert config.max_messages == 5


def _said(conversation: Conversation) -> list[tuple]:
    """Role, text and the ids of the calls of each message of a request."""
    return [
        (
            one["role"],
            one["content"],
            *(call["id"] for call in one.get("tool_calls", ())),
        )
        for one in conversation.to_messages()
    ]


class TestCallsAndTheirAnswers:
    """No provider takes a call without its answer, or an answer without its call."""

    def test_calls_nobody_answered_go_when_something_else_is_said(self):
        conv = Conversation()
        conv.append("assistant", "thinking", tool_calls=[_call("a"), _call("b")])
        conv.append("tool", "ok", tool_call_id="a")
        assert _said(conv) == [("assistant", "thinking", "a"), ("tool", "ok")]
        conv.append("user", "next")
        conv.append("assistant", "", tool_calls=[_call("c")])
        conv.append("user", "and then")
        conv.append("assistant", "I tried", tool_calls=[_call("d")])
        conv.append("user", "stop")
        assert _said(conv) == [
            ("assistant", "thinking", "a"),
            ("tool", "ok"),
            ("user", "next"),
            ("user", "and then"),
            ("assistant", "I tried"),
            ("user", "stop"),
        ]

    def test_an_answer_that_comes_too_late_is_left_out(self):
        conv = Conversation()
        said = conv.append("assistant", "", tool_calls=[_call("a"), _call("b")])
        conv.append("tool", "ok", tool_call_id="a")
        conv.append("tool", "again", tool_call_id="a")
        conv.append("tool", "whose?", tool_call_id="ghost")
        assert conv.owes_tool_response("b", said)
        assert not conv.owes_tool_response("a", said)
        conv.append("user", "next")
        assert not conv.owes_tool_response("b", said)
        conv.append("tool", "late", tool_call_id="b")
        assert _said(conv) == [("assistant", "", "a"), ("tool", "ok"), ("user", "next")]

    def test_a_saved_conversation_is_mended(self):
        rows = [
            {"role": "tool", "content": "whose?", "tool_call_id": "ghost"},
            {"role": "assistant", "content": "", "tool_calls": [_call("a")]},
            {"role": "user", "content": "one"},
            # Some services gave two calls of one answer the same id.
            {"role": "assistant", "content": "", "tool_calls": [_call("b")] * 3},
            {"role": "tool", "content": "1", "tool_call_id": "b"},
            {"role": "tool", "content": "2", "tool_call_id": "b"},
            {"role": "user", "content": "two"},
            {"role": "assistant", "content": "", "tool_calls": [_call("c")]},
        ]
        conv = Conversation.of([saved_message(row) for row in rows])
        assert _said(conv) == [
            ("user", "one"),
            ("assistant", "", "b", "b"),
            ("tool", "1"),
            ("tool", "2"),
            ("user", "two"),
        ]
        # The last call may still get its answer.
        conv.append("tool", "3", tool_call_id="c")
        assert _said(conv)[-2:] == [("assistant", "", "c"), ("tool", "3")]


class TestMessagesNeverChange:
    def test_a_copy_keeps_what_the_conversation_had(self):
        conv = Conversation()
        first = conv.append("user", "one", metadata={"turn_index": 1})
        conv.append("assistant", "two")
        before = conv.copy()
        other = conv.change(first, content="ONE")
        conv.append("user", "three")
        conv.truncate_from(1)
        assert [m.content for m in before.get_messages()] == ["one", "two"]
        assert [m.content for m in conv.get_messages()] == ["ONE"]
        assert other.is_same(first) and other.metadata == {"turn_index": 1}
        before.append("user", "elsewhere")
        assert len(conv) == 1

    def test_nothing_is_written_into_a_message(self):
        message = Conversation().append("user", "one", metadata={"turn_index": 1})
        with pytest.raises(AttributeError):
            message.content = "two"
        with pytest.raises(TypeError):
            message.metadata["turn_index"] = 2

    def test_a_part_that_its_maker_changes_later_stays_as_it_was_said(self):
        part = TextPart(text="one")
        message = Conversation().append("user", [part, ImagePart(url="x")])
        part.text = "two"
        assert message.content[0].text == "one"


# ── JSON round-trip ───────────────────────────────────────────────


class TestJsonRoundTrip:

    def test_multimodal(self):
        c = Conversation()
        c.append(
            "user",
            [
                TextPart(text="describe"),
                ImagePart(
                    url="https://x/a.png",
                    detail="high",
                    source_type="attachment",
                    source_name="a.png",
                ),
            ],
        )
        recovered = Conversation.from_json(c.to_json())
        parts = recovered.get_messages()[0].content
        assert isinstance(parts[0], TextPart)
        assert isinstance(parts[1], ImagePart)
        assert parts[1].detail == "high"
        assert parts[1].source_name == "a.png"

    def test_legacy_flat_image_shape(self):
        # Older sessions stored images as ``{type:"image_url", url, detail,
        # source_type, source_name}`` at the top level. Load must accept
        # that shape too.
        legacy = json.dumps(
            {
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image_url",
                                "url": "https://x/y.png",
                                "detail": "low",
                                "source_type": "emoji",
                                "source_name": "smile",
                            }
                        ],
                        "name": None,
                        "tool_call_id": None,
                        "tool_calls": None,
                        "extra_fields": None,
                        "metadata": {},
                    }
                ],
                "metadata": {
                    "created_at": "2024-01-01T00:00:00",
                    "updated_at": "2024-01-02T00:00:00",
                    "message_count": 1,
                    "total_chars": 0,
                },
            }
        )
        recovered = Conversation.from_json(legacy)
        msg = recovered.get_messages()[0]
        img = msg.content[0]
        assert img.url == "https://x/y.png"
        assert img.source_type == "emoji"

    def test_extra_fields_survive(self):
        c = Conversation()
        extras = {"reasoning_content": "secret reasoning"}
        c.append("assistant", "thinking...", extra_fields=extras)
        recovered = Conversation.from_json(c.to_json())
        assert (
            recovered.get_messages()[0].extra_fields.get("reasoning_content")
            == "secret reasoning"
        )


# ── ConversationMetadata defaults ────────────────────────────────


class TestSealing:
    def test_sealed_conversation_rejects_every_mutation(self):
        conv = Conversation()
        conv.append("system", "sys")
        conv.append("user", "hello")
        conv.seal()
        assert conv.sealed
        message = conv.get_messages()[-1]
        with pytest.raises(ConversationSealedError):
            conv.append("tool", "late result", tool_call_id="c1")
        with pytest.raises(ConversationSealedError):
            conv.append_message(message)
        with pytest.raises(ConversationSealedError):
            conv.truncate_from(1)
        with pytest.raises(ConversationSealedError):
            conv.clear()
        with pytest.raises(ConversationSealedError):
            conv.adopt_contents(Conversation())
        assert [m.content for m in conv.get_messages()] == ["sys", "hello"]

    def test_a_sealed_one_still_has_its_prompt_and_its_event_ids_renewed(self):
        conv = Conversation()
        prompt = conv.append("system", "sys")
        conv.seal()
        conv.change(prompt, content="another")
        assert [m.content for m in conv.get_messages()] == ["another"]


# ── PR3: background-job ack model on the wire ────────────────────


class TestPR3BackgroundAckOnWire:
    """A backgrounded tool call answers its slot immediately with a final
    ack; the real result later arrives as a separate user-role message."""

    def _bg_conversation(self) -> Conversation:
        c = Conversation()
        c.append("user", "start a long job")
        c.append(
            "assistant",
            "",
            tool_calls=[{"id": "call_bg", "type": "function"}],
        )
        c.append(
            "tool",
            "[bash running in background as job tool_x. "
            "The result will arrive as a separate message.]",
            tool_call_id="call_bg",
            name="bash",
            metadata={"job_id": "tool_x", "tool_result_phase": "final"},
        )
        c.append("assistant", "noted, I'll continue other work")
        c.append(
            "user",
            "[Tool bash completed]\nthe long job's real output",
        )
        return c

    def test_openai_messages_valid_after_bg_ack_and_late_result(self):
        msgs = self._bg_conversation().to_messages()
        roles = [m["role"] for m in msgs]
        # The call's slot is closed by the ack (tool follows the call).
        assert roles.count("tool") == 1
        tool = next(m for m in msgs if m["role"] == "tool")
        assert tool["tool_call_id"] == "call_bg"
        # The late result is an ordinary user message.
        assert roles[-1] == "user"

    def test_codex_pairing_fixes_nothing(self):
        from kohakuterrarium.llm.codex.format import fix_tool_call_pairing

        msgs = self._bg_conversation().to_messages()
        items: list[dict] = []
        for msg in msgs:
            role = msg.get("role")
            if role == "assistant":
                items.extend(
                    {
                        "type": "function_call",
                        "call_id": tc["id"],
                        "name": "bash",
                        "arguments": "{}",
                    }
                    for tc in msg.get("tool_calls", [])
                )
            elif role == "tool":
                items.append(
                    {
                        "type": "function_call_output",
                        "call_id": msg["tool_call_id"],
                        "output": msg["content"],
                    }
                )
        fixed = fix_tool_call_pairing(items)
        # The single call already has its output; nothing added or dropped.
        assert fixed == items
