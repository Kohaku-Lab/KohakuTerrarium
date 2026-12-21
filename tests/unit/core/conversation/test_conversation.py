"""Unit tests for :mod:`kohakuterrarium.core.conversation.conversation`."""

import json
from copy import deepcopy

import pytest

from kohakuterrarium.errors import ConversationSealedError
from kohakuterrarium.core.conversation.conversation import (
    Conversation,
    ConversationConfig,
    ConversationMetadata,
    _get_content_text_length,
    _is_empty_content,
)
from kohakuterrarium.llm.message import (
    FilePart,
    ImagePart,
    Message,
    TextPart,
)

# ── private helpers ──────────────────────────────────────────────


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
    conv = Conversation(ConversationConfig(sanitize_orphan_tool_calls=False))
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
    saved = conv.snapshot_messages()[0]
    assert saved["content"] == original
    assert saved["metadata"] == metadata
    assert saved["reasoning_content"] == "provider state"
    assert "metadata" not in conv.to_messages()[0]
    msg.content[0].text = "changed"
    msg.content[1].url = "https://new.example/image"
    msg.content[2].data_base64 = "BAUG"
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
    msg.content[1].url = "https://changed"
    wire = conv.to_messages()[0]["content"]
    assert wire[1]["image_url"]["url"] == "https://changed"
    assert wire[1]["image_url"]["extension"] == {"v": 1}
    assert wire[1]["meta"]["custom"] == {"caption": "persist"}
    wire[1]["meta"]["custom"]["caption"] = "mutated"
    assert conv.to_messages()[0]["content"][1]["meta"]["custom"]["caption"] == "persist"
    assert parts == original


def test_typed_parts_keep_object_identity():
    parts = [
        TextPart(text="caption"),
        ImagePart(url="https://example/image"),
        FilePart(name="a.txt", content="A"),
    ]
    msg = Conversation().append("user", parts)
    assert all(actual is original for actual, original in zip(msg.content, parts))


class TestGetContentTextLength:
    def test_none(self):
        assert _get_content_text_length(None) == 0

    def test_str(self):
        assert _get_content_text_length("hello") == 5

    def test_list_of_text_parts(self):
        parts = [TextPart(text="ab"), TextPart(text="cde")]
        assert _get_content_text_length(parts) == 5

    def test_list_includes_image_part_skipped(self):
        parts = [TextPart(text="hi"), ImagePart(url="x")]
        # Only TextParts counted.
        assert _get_content_text_length(parts) == 2


class TestIsEmptyContent:
    def test_none(self):
        assert _is_empty_content(None) is True

    def test_empty_str(self):
        assert _is_empty_content("") is True

    def test_whitespace_str(self):
        assert _is_empty_content("   \n\t") is True

    def test_nonempty_str(self):
        assert _is_empty_content("x") is False

    def test_empty_list(self):
        assert _is_empty_content([]) is True

    def test_list_with_blank_text_part(self):
        assert _is_empty_content([TextPart(text="")]) is True
        assert _is_empty_content([TextPart(text="   ")]) is True

    def test_list_with_real_text_part(self):
        assert _is_empty_content([TextPart(text="hi")]) is False

    def test_list_with_image_part(self):
        # ImagePart is meaningful — keep the message.
        assert _is_empty_content([ImagePart(url="x")]) is False

    def test_list_with_dict_text(self):
        assert _is_empty_content([{"type": "text", "text": "hi"}]) is False
        assert _is_empty_content([{"type": "text", "text": ""}]) is True

    def test_list_with_dict_non_text(self):
        assert _is_empty_content([{"type": "image_url"}]) is False

    def test_non_str_non_list(self):
        assert _is_empty_content(42) is False


# ── append / metadata ─────────────────────────────────────────────


class TestAppendBasic:
    def test_append_str(self):
        c = Conversation()
        msg = c.append("user", "hello")
        assert isinstance(msg, Message)
        assert msg.role == "user"
        assert msg.content == "hello"
        assert len(c) == 1
        assert bool(c) is True

    def test_append_multimodal(self):
        c = Conversation()
        parts = [TextPart(text="hi"), ImagePart(url="http://x/a.png")]
        c.append("user", parts)
        assert c.get_image_count() == 1
        assert c.get_messages()[0].is_multimodal()

    def test_metadata_updated(self):
        c = Conversation()
        c.append("user", "hello")
        c.append("assistant", "hi")
        assert c._metadata.message_count == 2
        assert c._metadata.total_chars == 7

    def test_empty_initial(self):
        c = Conversation()
        assert len(c) == 0
        assert bool(c) is False
        assert c.get_context_length() == 0
        assert c.get_image_count() == 0


class TestAppendMessage:
    def test_append_existing_message(self):
        c = Conversation()
        msg = Message(role="user", content="x")
        c.append_message(msg)
        assert c.get_last_message() is msg


# ── truncation ────────────────────────────────────────────────────


class TestTruncation:
    def test_zero_disables(self):
        c = Conversation(ConversationConfig(max_messages=0))
        for _ in range(100):
            c.append("user", "x")
        assert len(c) == 100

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
    def test_get_system_message(self):
        c = Conversation()
        c.append("user", "first")
        assert c.get_system_message() is None
        c.append("system", "sys")
        assert c.get_system_message().content == "sys"

    def test_get_last_message_empty(self):
        assert Conversation().get_last_message() is None

    def test_get_last_assistant(self):
        c = Conversation()
        c.append("user", "u")
        c.append("assistant", "a1")
        c.append("user", "u2")
        c.append("assistant", "a2")
        assert c.get_last_assistant_message().content == "a2"

    def test_get_last_assistant_when_none(self):
        c = Conversation()
        c.append("user", "u")
        assert c.get_last_assistant_message() is None

    def test_find_last_user_index(self):
        c = Conversation()
        assert c.find_last_user_index() == -1
        c.append("user", "u0")
        c.append("assistant", "a")
        c.append("user", "u1")
        c.append("assistant", "a2")
        assert c.find_last_user_index() == 2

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
    def test_removes_from_index(self):
        c = Conversation()
        for i in range(5):
            c.append("user", f"u{i}")
        removed = c.truncate_from(2)
        assert [m.content for m in removed] == ["u2", "u3", "u4"]
        assert [m.content for m in c.get_messages()] == ["u0", "u1"]

    def test_invalid_index_noop(self):
        c = Conversation()
        c.append("user", "x")
        assert c.truncate_from(99) == []
        assert c.truncate_from(-1) == []
        assert len(c) == 1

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


class TestClear:
    def test_keep_system(self):
        c = Conversation()
        c.append("system", "sys")
        c.append("user", "u")
        c.clear(keep_system=True)
        assert [m.role for m in c.get_messages()] == ["system"]

    def test_clear_all(self):
        c = Conversation()
        c.append("system", "sys")
        c.append("user", "u")
        c.clear(keep_system=False)
        assert len(c) == 0


# ── sanitize_orphan_tool_pairs ────────────────────────────────────


def _asst_with_tools(*ids, content=None):
    return {
        "role": "assistant",
        "content": content,
        "tool_calls": [{"id": i, "type": "function"} for i in ids],
    }


def _tool_result(tc_id: str, output: str = "ok"):
    return {"role": "tool", "tool_call_id": tc_id, "content": output}


class TestAdoptContents:
    def test_takes_messages_and_metadata_but_keeps_identity_and_config(self):
        config = ConversationConfig(max_messages=5, sanitize_orphan_tool_calls=False)
        target = Conversation(config)
        target.append("user", "old")
        source = Conversation()
        source.append("system", "sys")
        source.append("user", "new")

        target.adopt_contents(source)

        assert [m.content for m in target.get_messages()] == ["sys", "new"]
        assert target._metadata is source._metadata
        assert target.config is config
        assert config.max_messages == 5

    def test_later_appends_land_in_the_adopted_history(self):
        target = Conversation()
        source = Conversation()
        source.append("user", "a")
        target.adopt_contents(source)
        target.append("assistant", "b")
        assert [m.content for m in target.get_messages()] == ["a", "b"]


class TestSanitizeOrphans:
    def test_empty_passthrough(self):
        assert Conversation.sanitize_orphan_tool_pairs([]) == []

    def test_complete_pairing_preserved(self):
        msgs = [
            {"role": "user", "content": "hi"},
            _asst_with_tools("a"),
            _tool_result("a"),
            {"role": "assistant", "content": "done"},
        ]
        out = Conversation.sanitize_orphan_tool_pairs(msgs)
        assert out == msgs

    def test_orphan_tool_call_dropped(self):
        msgs = [
            _asst_with_tools("a", "b", content="thinking"),
            _tool_result("a"),
            # No tool result for "b".
            {"role": "user", "content": "next"},
        ]
        out = Conversation.sanitize_orphan_tool_pairs(msgs)
        # Assistant kept (it has content) but tool_calls reduced to id "a".
        kept = out[0]
        assert [tc["id"] for tc in kept["tool_calls"]] == ["a"]

    def test_assistant_dropped_when_all_orphaned_and_no_content(self):
        msgs = [
            _asst_with_tools("a"),
            {"role": "user", "content": "next"},  # no tool result for "a"
        ]
        out = Conversation.sanitize_orphan_tool_pairs(msgs)
        # Assistant removed entirely (no kept tool_calls, no content).
        assert [m["role"] for m in out] == ["user"]

    def test_assistant_kept_when_all_orphaned_but_has_text(self):
        msgs = [
            _asst_with_tools("a", content="I tried"),
            {"role": "user", "content": "next"},
        ]
        out = Conversation.sanitize_orphan_tool_pairs(msgs)
        # tool_calls key removed because empty.
        assistant = next(m for m in out if m["role"] == "assistant")
        assert "tool_calls" not in assistant
        assert assistant["content"] == "I tried"

    def test_orphan_tool_result_dropped(self):
        msgs = [
            {"role": "user", "content": "hi"},
            _tool_result("ghost"),  # no preceding assistant for this id
            {"role": "assistant", "content": "ok"},
        ]
        out = Conversation.sanitize_orphan_tool_pairs(msgs)
        assert all(m.get("role") != "tool" for m in out)

    def test_idempotent(self):
        msgs = [
            _asst_with_tools("a", "b", content="x"),
            _tool_result("a"),
            {"role": "user", "content": "next"},
        ]
        once = Conversation.sanitize_orphan_tool_pairs(msgs)
        twice = Conversation.sanitize_orphan_tool_pairs(once)
        assert once == twice


class TestSanitizeIntegration:
    def test_to_messages_applies_sanitizer(self):
        c = Conversation()
        c.append("assistant", "", tool_calls=[{"id": "x", "type": "function"}])
        c.append("user", "hi")  # no tool result for "x"
        msgs = c.to_messages()
        # Assistant message dropped — only user remains.
        roles = [m["role"] for m in msgs]
        assert "assistant" not in roles

    def test_sanitizer_disable(self):
        c = Conversation(ConversationConfig(sanitize_orphan_tool_calls=False))
        c.append("assistant", "", tool_calls=[{"id": "x", "type": "function"}])
        c.append("user", "hi")
        msgs = c.to_messages()
        # Assistant survives intact.
        assistant = next(m for m in msgs if m["role"] == "assistant")
        assert assistant.get("tool_calls") == [{"id": "x", "type": "function"}]


# ── JSON round-trip ───────────────────────────────────────────────


class TestJsonRoundTrip:
    def test_text_only(self):
        c = Conversation()
        c.append("system", "sys")
        c.append("user", "u")
        c.append("assistant", "a")
        recovered = Conversation.from_json(c.to_json())
        assert [m.content for m in recovered.get_messages()] == ["sys", "u", "a"]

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
        msg = c.append("assistant", "thinking...")
        msg.extra_fields = {"reasoning_content": "secret reasoning"}
        recovered = Conversation.from_json(c.to_json())
        assert (
            recovered.get_messages()[0].extra_fields.get("reasoning_content")
            == "secret reasoning"
        )


# ── repr ──────────────────────────────────────────────────────────


class TestRepr:
    def test_format(self):
        c = Conversation()
        c.append("user", "hello")
        r = repr(c)
        assert "messages=1" in r
        assert "context_chars=5" in r


# ── ConversationMetadata defaults ────────────────────────────────


class TestMetadataDefaults:
    def test_each_instance_independent(self):
        a = ConversationMetadata()
        b = ConversationMetadata()
        a.message_count = 10
        assert b.message_count == 0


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

    def test_check_writable_is_the_public_seal_gate(self):
        conv = Conversation()
        conv.check_writable()
        conv.seal()
        with pytest.raises(ConversationSealedError):
            conv.check_writable()
        conv.unseal()
        conv.check_writable()

    def test_unsealed_conversation_accepts_writes_again(self):
        conv = Conversation()
        conv.seal()
        conv.unseal()
        assert not conv.sealed
        conv.append("user", "again")
        assert len(conv) == 1

    def test_deserialized_conversation_starts_unsealed(self):
        conv = Conversation()
        conv.append("user", "x")
        restored = Conversation.from_json(conv.to_json())
        assert not restored.sealed
        restored.append("user", "y")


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
        # The late result is an ordinary user message — nothing orphaned.
        sanitizer = Conversation.sanitize_orphan_tool_pairs(msgs)
        assert len(sanitizer) == len(msgs)

    def test_conversation_is_valid_for_providers(self):
        c = self._bg_conversation()
        # Unanswered native call must not exist.
        assert c.unanswered_tool_call("call_bg") is None
        # Round trip preserves the model.
        recovered = Conversation.from_json(c.to_json())
        recovered_roles = [m.role for m in recovered.get_messages()]
        assert recovered_roles == [
            "user",
            "assistant",
            "tool",
            "assistant",
            "user",
        ]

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
