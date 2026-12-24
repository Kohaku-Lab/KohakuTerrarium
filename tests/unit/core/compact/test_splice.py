"""Where a conversation is cut for a compaction, and the summary in its place."""

import types

import pytest

from kohakuterrarium.core.compact import splice as splice_module
from kohakuterrarium.core.compact.config import CompactConfig
from kohakuterrarium.core.compact.splice import (
    count_keep_messages,
    select_compact_boundary,
    splice_conversation,
)
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.elide import estimate_messages_tokens
from kohakuterrarium.errors import ConversationSealedError


def _conversation(turns=6):
    conv = Conversation()
    conv.append("system", "sys")
    for index in range(turns):
        conv.append("user", f"u{index}")
        conv.append("assistant", f"a{index}")
    return conv


def _call(name):
    function = {"name": "bash", "arguments": "{}"}
    return {"id": name, "type": "function", "function": function}


def test_keeps_recent_turns():
    msgs = []
    for i in range(5):
        msgs.append(types.SimpleNamespace(role="user"))
        msgs.append(types.SimpleNamespace(role="assistant"))
    # 5 user turns, want to keep last 2 — counts back until 2 user msgs hit.
    keep = count_keep_messages(msgs, 2)
    # Walking from the end, we find 2 "user" within the last 4 entries.
    assert keep == 4


def test_half_cap_fallback_when_few_user_turns():
    # 1 user + 10 assistant/tool messages (no more users).
    msgs = [types.SimpleNamespace(role="user")]
    for _ in range(10):
        msgs.append(types.SimpleNamespace(role="assistant"))
    # Phase 1 finds only 1 user → fallback to half-cap.
    keep = count_keep_messages(msgs, CompactConfig.keep_recent_turns)
    # n = 11; half-cap = 5; n-1 = 10 → min = 5.
    assert keep == 5


def test_tool_feedback_does_not_count_as_user_turn():
    msgs = [types.SimpleNamespace(role="user", metadata={})]
    for _ in range(12):
        msgs.append(
            types.SimpleNamespace(role="user", metadata={"kind": "tool_results"})
        )
    assert count_keep_messages(msgs, 2) == len(msgs) // 2


def test_target_can_summarize_a_completed_500_call_tool_round():
    conv = Conversation()
    conv.append("system", "sys")
    conv.append("user", "run the batch")
    calls = [
        {
            "id": f"tc_{index}",
            "type": "function",
            "function": {"name": "work", "arguments": "{}"},
        }
        for index in range(500)
    ]
    conv.append("assistant", "", tool_calls=calls)
    for index in range(500):
        conv.append("tool", "x" * 350, tool_call_id=f"tc_{index}")

    messages = conv.get_messages()
    completed_boundary = select_compact_boundary(
        messages,
        8,
        target_tokens=10_000,
        prompt_tokens=50_000,
        summary_tokens=1_000,
    )
    assert completed_boundary == len(messages)

    conv._messages.pop()
    pending_boundary = select_compact_boundary(
        conv.get_messages(),
        8,
        target_tokens=10_000,
        prompt_tokens=50_000,
        summary_tokens=1_000,
    )
    assert pending_boundary == 2


def test_missing_usage_keeps_the_target_budget():
    conv = Conversation()
    conv.append("system", "sys")
    for index in range(10):
        conv.append("user", f"u{index} " + "x" * 3500)
        conv.append("assistant", "ok")
    messages = conv.get_messages()
    boundary = select_compact_boundary(
        messages, 8, target_tokens=5_000, prompt_tokens=0, summary_tokens=500
    )
    live = estimate_messages_tokens(messages[boundary:])
    assert 0 < live <= 4_500


def test_reattached_user_message_counts_against_the_target():
    conv = Conversation()
    conv.append("system", "sys")
    conv.append("user", "x" * 7_000)
    for _ in range(20):
        conv.append("assistant", "y" * 700)
    messages = conv.get_messages()
    boundary = select_compact_boundary(messages, 8, target_tokens=4_000)
    kept = [messages[1], *messages[boundary:]]
    assert boundary < len(messages)
    assert estimate_messages_tokens(kept) <= 4_000


def test_splice_rejects_sealed_conversation_untouched():
    conv = _conversation(turns=2)
    before = [(m.role, m.content) for m in conv.get_messages()]
    metadata_before = (conv._metadata.message_count, conv._metadata.total_chars)
    conv.seal()
    with pytest.raises(ConversationSealedError):
        splice_conversation(conv, 3, "ABANDONED_SUMMARY", 1)
    assert conv.sealed
    assert [(m.role, m.content) for m in conv.get_messages()] == before
    assert (
        conv._metadata.message_count,
        conv._metadata.total_chars,
    ) == metadata_before


def test_splice_is_all_or_nothing_when_building_fails(monkeypatch):
    conv = _conversation(turns=2)
    before = conv.get_messages()

    def broken_create_message(*args, **kwargs):
        raise RuntimeError("summary message build failed")

    monkeypatch.setattr(splice_module, "create_message", broken_create_message)
    with pytest.raises(RuntimeError):
        splice_conversation(conv, 3, "SUMMARY", 1)
    assert conv.get_messages() == before
    assert conv._metadata.message_count == len(before)


def test_a_cut_on_a_tool_result_is_refused():
    # Moving the cut back would keep what the summary already tells.
    conv = _conversation(turns=2)
    conv.append("assistant", "", tool_calls=[_call("tc")])
    conv.append("tool", "done", tool_call_id="tc")
    before = conv.get_messages()
    assert splice_conversation(conv, len(before) - 1, "S", 1) is False
    assert conv.get_messages() == before


@pytest.mark.parametrize("answered", [[], ["one"]])
def test_calls_that_still_run_stay_announced(answered):
    conv = _conversation()
    conv.append("assistant", "", tool_calls=[_call("one"), _call("two")])
    for name in answered:
        conv.append("tool", "result", tool_call_id=name)
    assert splice_conversation(conv, 5, "S", 1)
    announced = conv.get_messages()[-1 - len(answered)]
    assert [call["id"] for call in announced.tool_calls] == ["one", "two"]
