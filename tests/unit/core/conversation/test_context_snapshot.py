"""Detached context capture and provider-valid fork boundaries."""

from types import SimpleNamespace

from kohakuterrarium.core.conversation.context_snapshot import (
    ContextSnapshot,
    capture_agent_context,
    capture_context,
)
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.pinned import PinnedContext


def test_snapshot_is_detached_and_roundtrips_provider_fields():
    conversation = Conversation()
    conversation.append("system", "instructions")
    message = conversation.append(
        "assistant", "answer", extra_fields={"reasoning_content": "trace"}
    )
    message.metadata = {"branch_id": 2, "nested": [1]}
    snapshot = capture_context(conversation, provenance={"branch_path": [[1, 2]]})
    message.content = "changed"
    message.metadata["nested"].append(2)
    exported = snapshot.messages
    exported[1]["content"] = "also changed"
    child = snapshot.conversation()
    assert child.to_messages()[1]["content"] == "answer"
    assert child.to_messages()[1]["reasoning_content"] == "trace"
    assert child.get_messages()[1].metadata["nested"] == [1]
    assert ContextSnapshot.from_dict(snapshot.to_dict()) == snapshot


def _calls(conversation, text, *ids):
    function = {"name": "bake", "arguments": "{}"}
    calls = [{"id": one, "type": "function", "function": function} for one in ids]
    conversation.append("assistant", text, tool_calls=calls)


def test_a_call_that_runs_in_the_background_is_answered_and_an_open_one_is_not():
    """A provider takes no call without a result right behind it."""
    conversation = Conversation()
    conversation.append("system", "system")
    conversation.append("user", "question")
    _calls(conversation, "both", "slow", "quick")
    running = conversation.append("tool", "runs", tool_call_id="slow")
    running.metadata = {"tool_result_phase": "pending"}
    conversation.append("tool", "result", tool_call_id="quick")
    conversation.append("user", "later")
    before = len(conversation.get_messages())
    _calls(conversation, "now", "running", "fork-call")
    running = conversation.append("tool", "runs too", tool_call_id="running")
    running.metadata = {"tool_result_phase": "pending"}
    captured = capture_context(conversation).conversation()
    assert captured.to_messages() == conversation.to_messages()[:before]
    assert len(conversation.get_messages()) == before + 2


def test_settled_tool_pairs_and_multimodal_references_survive():
    conversation = Conversation()
    conversation.append(
        "user", [{"type": "image_url", "image_url": {"url": "file:///image.png"}}]
    )
    conversation.append(
        "assistant",
        None,
        tool_calls=[
            {
                "id": "a",
                "type": "function",
                "function": {"name": "read", "arguments": "{}"},
            }
        ],
    )
    conversation.append("tool", "evidence", tool_call_id="a")
    child = capture_context(conversation).conversation()
    assert (
        child.to_messages()[0]["content"][0]["image_url"]["url"] == "file:///image.png"
    )
    assert child.to_messages()[2]["tool_call_id"] == "a"
    assert child.to_messages() == conversation.to_messages()


def test_agent_capture_carries_pins_right_after_system():
    conversation = Conversation()
    conversation.append("system", "S")
    conversation.append("user", "hi")
    pins = PinnedContext()
    pins.pin("persona", "user", "PIN")
    agent = SimpleNamespace(
        controller=SimpleNamespace(conversation=conversation, pinned=pins),
        config=SimpleNamespace(name="bot"),
        session_store=None,
        llm=SimpleNamespace(model="m"),
    )
    snapshot = capture_agent_context(agent)
    assert [m["content"] for m in snapshot.messages] == ["S", "PIN", "hi"]
    assert snapshot.messages[1]["metadata"] == {"pinned": "persona"}
    assert len(conversation) == 2
