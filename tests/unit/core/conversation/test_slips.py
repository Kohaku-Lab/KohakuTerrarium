"""Unit tests for :mod:`kohakuterrarium.core.conversation.slips`."""

import json

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.compact.text import format_messages_for_summary
from kohakuterrarium.core.conversation.locator import is_user_turn_message
from kohakuterrarium.core.conversation.slips import (
    AT_END,
    SLIPS_KEY,
    WORKING_SLIP,
    join_loose_slips,
    loaded_messages,
    loaded_metadata,
    placed_slips,
    put_slip,
    render_slips,
    replay_slip,
    slips_after_drop,
    slips_metadata,
    without_slips,
    without_slip_text,
)
from kohakuterrarium.core.slips.model import Slip
from kohakuterrarium.llm.message import FilePart, ImagePart, TextPart, create_message

SLIPS = [[0, "<a>"], [3, "<b>"]]
PARTS = [{"type": "text", "text": "one"}, {"type": "image_url", "image_url": {}}]


def _slip(text):
    return {"type": "text", "text": text}


class TestMetadata:
    def test_empty_slips_leave_no_metadata_key(self):
        assert slips_metadata([]) == {}

    def test_slips_are_stored_as_position_text_pairs(self):
        assert slips_metadata(SLIPS) == {SLIPS_KEY: SLIPS}

    def test_the_saved_key_is_slips(self):
        assert SLIPS_KEY == "slips"

    def test_loaded_metadata_moves_the_old_key_and_leaves_the_rest(self):
        saved = {"model_notes": SLIPS, "turn_index": 2}
        assert loaded_metadata(saved) == {"slips": SLIPS, "turn_index": 2}
        assert saved == {"model_notes": SLIPS, "turn_index": 2}
        assert loaded_metadata({"slips": SLIPS}) == {"slips": SLIPS}
        assert loaded_metadata({"turn_index": 2}) == {"turn_index": 2}
        assert loaded_metadata(None) == {}

    def test_loaded_messages_converts_messages_and_keeps_damaged_entries(self):
        saved = [
            {"role": "user", "content": "one", "metadata": {"model_notes": SLIPS}},
            {"role": "user", "content": "two", "metadata": None},
            {"role": "assistant", "content": "three"},
            "damaged",
        ]
        loaded = loaded_messages(saved)
        assert loaded[0]["metadata"] == {"slips": SLIPS}
        assert loaded[1:] == saved[1:]
        assert "slips" not in saved[0]["metadata"]


class TestRendering:
    def test_text_content_gets_slips_inserted_at_their_offsets(self):
        assert render_slips("onetwo", SLIPS) == "<a>one<b>two"

    def test_list_content_gets_slip_text_parts_at_part_indexes(self):
        assert render_slips(list(PARTS), [[0, "<a>"], [2, "<b>"]]) == [
            _slip("<a>"),
            PARTS[0],
            PARTS[1],
            _slip("<b>"),
        ]

    def test_content_without_slips_is_returned_unchanged(self):
        content = list(PARTS)
        assert render_slips(content, None) is content
        assert render_slips(content, []) is content
        assert render_slips("plain", None) == "plain"

    def test_positions_past_the_end_append_at_the_end(self):
        assert render_slips("one", [[9, "<x>"]]) == "one<x>"
        assert render_slips(list(PARTS), [[9, "<x>"]]) == [*PARTS, _slip("<x>")]

    def test_positions_keep_their_order_and_never_drop_text(self):
        slips = [[0, "<a>"], [1, "<m>"], [2, "<b>"]]
        assert render_slips("abcd", slips) == "<a>a<m>b<b>cd"
        assert render_slips("abcd", [[2, "<b>"], [0, "<a>"]]) == "ab<b><a>cd"

    def test_slips_after_drop_moves_positions_up_by_dropped_parts(self):
        assert slips_after_drop(SLIPS, [True, True, True, True]) == SLIPS
        assert slips_after_drop(SLIPS, [False, True, True, True]) == [
            [0, "<a>"],
            [2, "<b>"],
        ]


class TestStripping:
    def test_without_slip_text_removes_the_working_slip(self):
        text = f"{WORKING_SLIP}\n\nTASK A"
        assert without_slip_text(text) == "\n\nTASK A"
        assert without_slip_text("TASK A") == "TASK A"

    def test_without_slip_text_leaves_other_bracketed_text_alone(self):
        text = "keep [User message 1 of 2] and [The user paused your work.]"
        assert without_slip_text(text) == text

    def test_without_slips_drops_only_the_slips_key(self):
        messages = [
            {"role": "user", "content": "one", "metadata": {SLIPS_KEY: SLIPS}},
            {"role": "user", "content": "two", "metadata": {"keep": 1}},
            {"role": "assistant", "content": "three"},
        ]
        assert without_slips(messages) == [
            {"role": "user", "content": "one"},
            {"role": "user", "content": "two", "metadata": {"keep": 1}},
            {"role": "assistant", "content": "three"},
        ]
        assert messages[0]["metadata"] == {SLIPS_KEY: SLIPS}


class TestConversation:
    def _conversation(self):
        conversation = Conversation()
        conversation.append("system", "sys")
        conversation.append("user", "onetwo", metadata={SLIPS_KEY: SLIPS})
        conversation.append(
            "user",
            [FilePart(name="a.txt", content="A"), ImagePart(url="u"), TextPart("end")],
            metadata={SLIPS_KEY: [[0, "<a>"], [2, "<b>"]]},
        )
        return conversation

    def test_only_a_model_request_shows_the_slips(self):
        conversation = self._conversation()
        plain = conversation.to_messages()
        assert "<a>" not in json.dumps(plain)
        assert conversation.snapshot_messages()[1]["content"] == "onetwo"
        request = conversation.to_messages(slips=True)
        assert request[1] == {"role": "user", "content": "<a>one<b>two"}
        assert [p.get("text", p["type"]) for p in request[2]["content"]] == [
            "<a>",
            "file",
            "image_url",
            "<b>",
            "end",
        ]
        assert request[0] == plain[0]
        assert conversation.to_messages() == plain

    def test_json_round_trip_keeps_slips_beside_the_same_parts(self):
        # Conversation JSON drops file parts, so later positions move up.
        loaded = Conversation.from_json(self._conversation().to_json())
        request = loaded.to_messages(slips=True)
        assert request[1]["content"] == "<a>one<b>two"
        assert [p.get("text", p["type"]) for p in request[2]["content"]] == [
            "<a>",
            "image_url",
            "<b>",
            "end",
        ]

    def test_json_with_the_old_key_loads_as_slips(self):
        conversation = self._conversation()
        expected = conversation.to_messages(slips=True)[:2]
        saved = conversation.to_json().replace('"slips"', '"model_notes"')
        loaded = Conversation.from_json(saved)
        assert loaded.to_messages(slips=True)[:2] == expected
        assert "model_notes" not in loaded.to_json()

    def test_workspace_notice_next_to_a_slipped_message_keeps_both(self):
        conversation = Conversation()
        conversation.append("user", "moved", metadata={"kind": "workspace_moved"})
        conversation.append("user", "onetwo", metadata={SLIPS_KEY: SLIPS})
        assert conversation.to_messages(slips=True) == [
            {"role": "user", "content": "moved\n\n<a>one<b>two"}
        ]

    def test_snapshot_keeps_clean_content_and_slip_metadata(self):
        snapshot = self._conversation().snapshot_messages()
        assert snapshot[1]["content"] == "onetwo"
        assert snapshot[1]["metadata"] == {SLIPS_KEY: SLIPS}
        assert "metadata" not in self._conversation().to_messages()[1]


class TestPlacing:
    def test_sourced_slips_stand_first_in_order_before_the_working_slip(self):
        metadata = {SLIPS_KEY: [[0, "<working>"]]}
        put_slip("user", metadata, Slip("one", "a"))
        put_slip("user", metadata, Slip("two", "b"))
        assert (
            render_slips("typed", metadata[SLIPS_KEY]) == "one\n\ntwo\n\n<working>typed"
        )
        assert [slip.text for slip in placed_slips(metadata)] == ["one", "two"]

    def test_tool_results_get_theirs_behind_also_after_the_text_shrinks(self):
        metadata = {"kind": "tool_results"}
        put_slip("user", metadata, Slip("note", "a"))
        assert render_slips("a long result", metadata[SLIPS_KEY]).endswith("\n\nnote")
        assert render_slips("short", metadata[SLIPS_KEY]) == "short\n\nnote"

    def test_a_tool_message_keeps_its_text_and_a_user_message_follows_it(self):
        conversation = Conversation()
        conversation.append("user", "go")
        call = {"id": "c", "type": "function", "function": {"name": "t"}}
        conversation.append("assistant", "", tool_calls=[call])
        tool = conversation.append("tool", "result", tool_call_id="c", name="t")
        put_slip(tool.role, tool.metadata, Slip("one", "a"))
        put_slip(tool.role, tool.metadata, Slip("two", "b"))
        sent = conversation.to_messages(slips=True)
        assert sent[-2]["content"] == "result"
        assert sent[-1] == {"role": "user", "content": "one\n\ntwo"}
        assert len(conversation.to_messages()) == 3

        # The next message joins it, as one with the user's words last.
        conversation.append("user", "and")
        sent = conversation.to_messages(slips=True)
        assert sent[-1] == {"role": "user", "content": "one\n\ntwo\n\nand"}
        assert conversation.to_messages()[-1]["content"] == "and"

    def test_a_replayed_slip_lands_once(self):
        messages = [{"role": "user", "content": "x"}]
        slip = Slip("note", "a")
        replay_slip(messages, slip)
        replay_slip(messages, slip)
        assert [s.id for s in placed_slips(messages[0]["metadata"])] == [slip.id]

    def test_a_slip_without_a_message_waits_for_the_one_before(self):
        tail = []
        replay_slip(tail, Slip("note", "a"))
        assert not is_user_turn_message(create_message(**tail[0]))
        messages = [{"role": "tool", "content": "r", "tool_call_id": "c"}]
        rest = {"role": "assistant", "content": "rest"}
        assert join_loose_slips(messages, [*tail, rest]) == [rest]
        assert [s.text for s in placed_slips(messages[0]["metadata"])] == ["note"]
        assert join_loose_slips(messages, [rest]) == [rest]
        assert join_loose_slips(messages, []) == []

    def test_only_slips_meant_for_it_reach_a_summary(self):
        conversation = Conversation()
        for role, extra in (("user", {}), ("tool", {"tool_call_id": "c"})):
            message = conversation.append(role, role.upper() + "-TEXT", **extra)
            put_slip(role, message.metadata, Slip("SECRET", "a"))
            put_slip(role, message.metadata, Slip("SHARED", "a", in_summary=True))
        conversation.append("user", "x", metadata={SLIPS_KEY: [[0, "OLD "]]})
        text = format_messages_for_summary(conversation.get_messages())
        assert "SECRET" not in text and text.count("SHARED") == 2
        assert "USER-TEXT" in text and "TOOL-TEXT" in text and "OLD x" in text

    def test_dropped_parts_keep_a_slip_at_the_end_there(self):
        slips = [[1, "a", {"id": "1"}], [AT_END, "b", {"id": "2"}]]
        assert slips_after_drop(slips, [False, True]) == [
            [0, "a", {"id": "1"}],
            [AT_END, "b", {"id": "2"}],
        ]
