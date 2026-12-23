"""Unit tests for :mod:`kohakuterrarium.core.conversation.slips`."""

import json

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.slips import (
    SLIPS_KEY,
    WORKING_SLIP,
    loaded_messages,
    loaded_metadata,
    slips_after_drop,
    slips_metadata,
    render_slips,
    without_slips,
    without_slip_text,
)
from kohakuterrarium.llm.message import FilePart, ImagePart, TextPart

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
