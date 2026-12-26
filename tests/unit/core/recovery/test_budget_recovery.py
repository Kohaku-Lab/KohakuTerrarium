"""Emergency recovery preserves internal identity without leaking it to providers."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.recovery.budget import (
    apply_context_repair,
    attach_recovery_hooks,
    repair_controller,
    sync_emergency_drop_conversation,
)
from kohakuterrarium.core.agent.turn.requests import attach_request_slips
from kohakuterrarium.core.controller.context import (
    event_slips,
    format_events_for_context,
)
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.slips import (
    WORKING_SLIP,
    put_slip,
    slips_metadata,
)
from kohakuterrarium.core.events import (
    create_tool_complete_event,
    create_user_input_event,
)
from kohakuterrarium.core.slips.model import Slip
from kohakuterrarium.llm.recovery.context_repair import ContextRepair
from kohakuterrarium.llm.message import (
    FilePart,
    ImagePart,
    TextPart,
    content_parts_to_dicts,
    join_user_contents,
    normalize_content_parts,
)
from kohakuterrarium.llm.recovery.errors import drop_last_tool_round


def _conversation():
    conv = Conversation()
    conv.append("system", "system", metadata={"kind": "system"})
    conv.append("tool", "orphan", tool_call_id="missing", metadata={"turn_index": 0})
    conv.append("user", "repeat", metadata={"turn_index": 1, "branch_id": 1})
    for number in (1, 2):
        identity = {"turn_index": number, "branch_id": number, "kind": "tool_feedback"}
        conv.append(
            "assistant",
            "",
            tool_calls=[
                {
                    "id": f"call_{number}",
                    "type": "function",
                    "function": {"name": "read[abcdef]", "arguments": "{}"},
                }
            ],
            metadata=identity,
            extra_fields={"reasoning_content": f"thought {number}"},
        )
        conv.append(
            "tool",
            "result",
            name="read[abcdef]",
            tool_call_id=f"call_{number}",
            metadata=identity,
        )
    conv.append("user", "repeat", metadata={"turn_index": 3, "branch_id": 2})
    return conv


def _sync(conv, recovered):
    agent = SimpleNamespace(controller=SimpleNamespace(conversation=conv))
    sync_emergency_drop_conversation(agent, recovered)
    assert agent.controller.conversation is conv


def test_preserves_surviving_identity_and_snapshot_round_trip():
    conv = _conversation()
    original = deepcopy(conv.snapshot_messages())
    request = conv.to_messages()
    assert all("metadata" not in msg for msg in request)
    dropped, recovered = drop_last_tool_round(request)
    assert dropped == 1
    untouched = deepcopy(recovered)
    _sync(conv, recovered)

    expected = [msg["metadata"] for msg in original[:4]] + [
        {},
        original[-1]["metadata"],
    ]
    assert [msg.metadata for msg in conv.get_messages()] == expected
    assert conv.to_messages() == recovered
    assert recovered == untouched
    assert conv.get_messages()[2].extra_fields == {"reasoning_content": "thought 1"}
    assert conv.get_messages()[3].name == "read"
    assert conv.get_messages()[4].content.startswith("[tool-result truncated]")
    assert all("metadata" not in msg.extra_fields for msg in conv.get_messages())
    assert (
        Conversation.from_json(conv.to_json()).snapshot_messages()
        == conv.snapshot_messages()
    )

    _, second = drop_last_tool_round(conv.to_messages())
    _sync(conv, second)
    assert [msg.metadata for msg in conv.get_messages()] == [
        expected[0],
        expected[1],
        {},
        {},
        expected[-1],
    ]
    assert all("metadata" not in msg for msg in conv.to_messages())


def _media_conversation():
    conv = Conversation()
    conv.append("system", "sys", metadata={"kind": "system"})
    conv.append(
        "user",
        [TextPart(text="look"), ImagePart(url="file:///a.png")],
        metadata={"turn_index": 1, "branch_id": 1},
    )
    conv.append(
        "assistant",
        "",
        tool_calls=[
            {
                "id": "c1",
                "type": "function",
                "function": {"name": "read", "arguments": "{}"},
            }
        ],
        metadata={"turn_index": 1, "kind": "tool_feedback"},
    )
    conv.append(
        "tool",
        [TextPart(text="PDF: doc.pdf"), ImagePart(url="data:image/png;base64,AA")],
        name="read",
        tool_call_id="c1",
        metadata={"turn_index": 1, "kind": "tool_feedback"},
    )
    return conv


def test_context_repair_strips_newest_media_and_keeps_every_identity():
    conv = _media_conversation()
    identities = [msg.metadata for msg in conv.get_messages()]
    repair = ContextRepair("strip_media", "newest", "invalid_image: page 3")
    assert apply_context_repair(conv, repair) == 1
    assert [msg.metadata for msg in conv.get_messages()] == identities
    messages = conv.to_messages()
    assert [p["type"] for p in messages[1]["content"]] == ["text", "image_url"]
    tool = messages[3]["content"]
    assert [p["type"] for p in tool] == ["text", "text"]
    assert "invalid_image: page 3" in tool[1]["text"]
    assert messages[3]["tool_call_id"] == "c1"
    # The repaired request matches what the provider retried with.
    assert repair.apply(_media_conversation().to_messages())[1] == messages


def test_context_repair_that_changes_nothing_leaves_the_conversation():
    conv = _media_conversation()
    assert apply_context_repair(conv, ContextRepair("strip_media", "all", "x")) == 2
    stripped = conv.snapshot_messages()
    assert apply_context_repair(conv, ContextRepair("strip_media", "all", "x")) == 0
    assert conv.snapshot_messages() == stripped


def test_attached_hooks_route_drop_and_repair_to_the_agent_controller():
    class _Provider:
        def __init__(self):
            self.drops, self.repairs = [], []

        def on_emergency_drop(self, callback):
            self.drops.append(callback)

        def on_context_repair(self, callback):
            self.repairs.append(callback)

    conv = _media_conversation()
    agent = SimpleNamespace(
        _on_provider_emergency_drop=lambda m: None,
        controller=SimpleNamespace(conversation=conv),
    )
    provider = _Provider()
    attach_recovery_hooks(agent, provider)
    assert provider.drops == [agent._on_provider_emergency_drop]
    provider.repairs[0](ContextRepair("strip_media", "all", "too big"))
    assert all(
        part["type"] == "text"
        for msg in conv.to_messages()
        if isinstance(msg["content"], list)
        for part in msg["content"]
    )
    assert repair_controller(SimpleNamespace(), ContextRepair("strip_media")) == 0


def _noted_conversation():
    """``_media_conversation`` plus queued messages whose slips only the model reads."""
    conv = _media_conversation()
    conv.append(
        "user",
        "B\n\nC",
        metadata={"slips": [[0, "<1>"], [3, "<2>"]], "origin_known": False},
    )
    conv.append(
        "user",
        [
            TextPart(text="D"),
            ImagePart(url="file:///d.png"),
            FilePart(name="d.txt", content="d"),
            TextPart(text="E"),
        ],
        metadata={"slips": [[0, "<1>"], [3, "<2>"]], "turn_index": 2},
    )
    return conv


def _texts(message):
    return [part.get("text", part["type"]) for part in message["content"]]


def test_emergency_drop_keeps_the_slip_of_a_dropped_tool_result():
    conv = Conversation()
    conv.append("user", "go")
    call = {"id": "c", "type": "function", "function": {"name": "t"}}
    conv.append("assistant", "", tool_calls=[call])
    told = {}
    put_slip("tool", told, Slip("still true", "notes"))
    conv.append("tool", "result", tool_call_id="c", name="t", metadata=told)
    _, recovered = drop_last_tool_round(conv.to_messages(slips=True))
    _sync(conv, recovered)
    assert [m.role for m in conv.get_messages()] == ["user", "user"]
    assert conv.to_messages(slips=True)[-1]["content"].endswith("still true")
    assert "still true" not in conv.to_messages()[-1]["content"]


@pytest.mark.parametrize("change", [None, "injection", "resolved file"])
def test_emergency_drop_keeps_notes_out_of_the_conversation_text(change):
    conv = _noted_conversation()
    request = conv.to_messages(slips=True)
    if change == "injection":
        request.insert(1, {"role": "user", "content": "plugin context"})
    elif change:
        request[-1]["content"][4] = {"type": "text", "text": "File: d.txt\nd"}
    _, recovered = drop_last_tool_round(request)
    _sync(conv, recovered)
    text, parts = conv.to_messages()[-2:]
    assert text["content"] == "B\n\nC"
    assert _texts(parts) == ["D", "image_url", "file", "E"]
    text, parts = conv.to_messages(slips=True)[-2:]
    assert text["content"] == "<1>B\n\n<2>C"
    assert _texts(parts) == ["<1>", "D", "image_url", "file", "<2>", "E"]
    assert conv.get_messages()[-1].metadata["turn_index"] == 2


@pytest.mark.parametrize("last", ["C", [TextPart(text="C"), ImagePart(url="u")]])
def test_emergency_drop_separates_messages_a_workspace_notice_joined(last):
    conv = _media_conversation()
    conv.append("user", "B", metadata={"slips": [[0, "<1>"]]})
    conv.append("user", "moved", metadata={"kind": "workspace_moved"})
    conv.append("user", last, metadata={"slips": [[0, "<2>"]]})
    _, recovered = drop_last_tool_round(conv.to_messages(slips=True))
    _sync(conv, recovered)
    assert [m.content for m in conv.get_messages()[-3:]] == ["B", "moved", last]
    request = repr(conv.to_messages(slips=True)[-1])
    assert request.index("<1>B") < request.index("moved") < request.index("<2>")


def test_context_repair_moves_notes_with_the_parts_around_a_removed_image():
    conv = _noted_conversation()
    assert apply_context_repair(conv, ContextRepair("strip_media", "newest", "no")) == 1
    plain = conv.to_messages()[-1]
    assert _texts(plain)[:3] == ["D", "file", "E"]
    assert "image(s) removed" in _texts(plain)[3]
    noted = conv.to_messages(slips=True)
    assert _texts(noted[-1])[:5] == ["<1>", "D", "file", "<2>", "E"]
    assert noted[-2]["content"] == "<1>B\n\n<2>C"
    assert conv.get_messages()[-2].metadata["origin_known"] is False


def _file_folded_conversation():
    conv = _media_conversation()
    tool = create_tool_complete_event(
        job_id="t1",
        content=[TextPart(text="first"), FilePart(name="a.txt", content="A")],
    )
    formatted = format_events_for_context([tool])
    resolved = (
        content_parts_to_dicts(formatted) if isinstance(formatted, list) else formatted
    )
    user = create_user_input_event("TASK B", source="web")
    entries = [(tool, resolved), (user, "TASK B")]
    attach_request_slips([tool, user], [user], working=True)
    content, starts = join_user_contents(
        [normalize_content_parts(c) for _, c in entries]
    )
    conv.append(
        "user",
        content,
        metadata={
            "origin_known": False,
            **slips_metadata(event_slips([tool, user], starts)),
        },
    )
    return conv


def _assert_working_note_precedes_task_b(conv):
    message = conv.to_messages(slips=True)[-1]
    texts = _texts(message)
    assert texts.index("file") < texts.index(WORKING_SLIP + "\n\n")
    assert texts.count(WORKING_SLIP + "\n\n") == 1
    assert texts[texts.index(WORKING_SLIP + "\n\n") + 1] == "TASK B"
    joined = "".join(part.get("text", "") for part in message["content"])
    assert joined.endswith("\n\n" + WORKING_SLIP + "\n\nTASK B")


def test_context_repair_keeps_the_working_note_beside_the_user_text_after_a_file():
    conv = _file_folded_conversation()
    assert apply_context_repair(conv, ContextRepair("strip_media", "newest", "no")) == 1
    _assert_working_note_precedes_task_b(conv)


def test_emergency_drop_keeps_the_working_note_beside_the_user_text_after_a_file():
    conv = _file_folded_conversation()
    _, recovered = drop_last_tool_round(conv.to_messages(slips=True))
    _sync(conv, recovered)
    _assert_working_note_precedes_task_b(conv)


@pytest.mark.parametrize("change", ["injection", "rewrite", "reorder"])
def test_does_not_guess_identity_when_recovered_request_differs(change):
    conv = _conversation()
    _, recovered = drop_last_tool_round(conv.to_messages())
    if change == "injection":
        recovered.insert(1, {"role": "user", "content": "plugin context"})
    elif change == "rewrite":
        recovered[-1] = {**recovered[-1], "content": "rewritten"}
    else:
        recovered[0], recovered[1] = recovered[1], recovered[0]
    _sync(conv, recovered)
    assert conv.to_messages() == recovered
    assert all(msg.metadata == {} for msg in conv.get_messages())
