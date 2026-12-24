"""What a provider's own record of an answer says after its calls were repaired."""

import json

from kohakuterrarium.core.conversation.calls import sendable_calls
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.native_calls import read_native_calls
from kohakuterrarium.llm.anthropic.format import assistant_message
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.llm.message import KT_CONTENT_KEY


def test_the_provider_state_names_repaired_calls_like_the_message():
    """Blocks with the old id would leave the results without their call."""
    conversation = Conversation()
    old = {"id": "a", "type": "function", "function": {"name": "x", "arguments": "{}"}}
    conversation.append("assistant", "", tool_calls=[old])
    conversation.append("tool", "done", tool_call_id="a")
    broken = json.dumps({"_raw": '{"n": '})
    calls = [NativeToolCall("a", "x", "{}"), NativeToolCall("a", "no name!", broken)]
    blocks = [
        {"type": "thinking", "thinking": "hm", "signature": "s"},
        {"type": "tool_use", "id": "a", "name": "x", "input": {}},
        {"type": "tool_use", "id": "a", "name": "no name!", "input": None},
    ]
    fields = {
        KT_CONTENT_KEY: blocks,
        "_kt_tool_call_extra": {"a": {"signature": "g"}},
        "_kt_assistant_segments": [
            {"type": "tool_call_ref", "call_id": "a"},
            {"type": "tool_call_ref", "call_id": "a"},
        ],
    }
    read, state = read_native_calls(calls, conversation, Registry(), fields)
    ids = [call.id for call in read]
    assert len({"a", *ids}) == 3
    assert [bool(call.fault) for call in read] == [False, True]
    message = {"tool_calls": [call.announced() for call in read], **state}
    sent = [b for b in assistant_message(message)["content"] if b["type"] == "tool_use"]
    assert [block["id"] for block in sent] == ids
    assert [block["name"] for block in sent] == [call.name for call in read]
    assert all(isinstance(block["input"], dict) for block in sent)
    assert set(state["_kt_tool_call_extra"]) == set(ids)
    assert [ref["call_id"] for ref in state["_kt_assistant_segments"]] == ids
    assert blocks[1]["id"] == "a"

    # The same answer as an older KT saved it, after a round with the same id.
    raw = [
        {"id": c.id, "function": {"name": c.name, "arguments": c.arguments}}
        for c in calls
    ]
    result = {"role": "tool", "tool_call_id": "a"}
    round_before = [
        {"role": "assistant", "content": "", "tool_calls": [old]},
        {**result, "content": "zero"},
    ]
    saved = [
        *round_before,
        {"role": "assistant", "content": "", "tool_calls": raw, **fields},
        {**result, "content": "one"},
        {**result, "content": "two"},
        {**result, "content": "of no call"},
    ]
    sent = sendable_calls(saved, ())
    assert sent[:2] == round_before
    _, _, message, *results = sent
    assert [r["content"] for r in results] == ["one", "two"]
    ids = [r["tool_call_id"] for r in results]
    assert len({"a", *ids}) == 3
    parts = assistant_message(message)["content"]
    assert [b["id"] for b in parts if b["type"] == "tool_use"] == ids
    assert sendable_calls(saved, ()) == sent
