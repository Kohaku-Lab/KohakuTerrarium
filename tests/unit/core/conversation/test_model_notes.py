"""Unit tests for :mod:`kohakuterrarium.core.conversation.model_notes`."""

import json

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.model_notes import (
    MODEL_NOTES_KEY,
    WORKING_NOTE,
    notes_after_drop,
    notes_metadata,
    render_model_notes,
    without_model_notes,
    without_note_text,
)
from kohakuterrarium.llm.message import FilePart, ImagePart, TextPart

NOTES = [[0, "<a>"], [3, "<b>"]]
PARTS = [{"type": "text", "text": "one"}, {"type": "image_url", "image_url": {}}]


def _note(text):
    return {"type": "text", "text": text}


class TestMetadata:
    def test_empty_notes_leave_no_metadata_key(self):
        assert notes_metadata([]) == {}

    def test_notes_are_stored_as_position_text_pairs(self):
        assert notes_metadata(NOTES) == {MODEL_NOTES_KEY: NOTES}


class TestRendering:
    def test_text_content_gets_notes_inserted_at_their_offsets(self):
        assert render_model_notes("onetwo", NOTES) == "<a>one<b>two"

    def test_list_content_gets_note_text_parts_at_part_indexes(self):
        assert render_model_notes(list(PARTS), [[0, "<a>"], [2, "<b>"]]) == [
            _note("<a>"),
            PARTS[0],
            PARTS[1],
            _note("<b>"),
        ]

    def test_content_without_notes_is_returned_unchanged(self):
        content = list(PARTS)
        assert render_model_notes(content, None) is content
        assert render_model_notes(content, []) is content
        assert render_model_notes("plain", None) == "plain"

    def test_positions_past_the_end_append_at_the_end(self):
        assert render_model_notes("one", [[9, "<x>"]]) == "one<x>"
        assert render_model_notes(list(PARTS), [[9, "<x>"]]) == [*PARTS, _note("<x>")]

    def test_positions_keep_their_order_and_never_drop_text(self):
        notes = [[0, "<a>"], [1, "<m>"], [2, "<b>"]]
        assert render_model_notes("abcd", notes) == "<a>a<m>b<b>cd"
        assert render_model_notes("abcd", [[2, "<b>"], [0, "<a>"]]) == "ab<b><a>cd"

    def test_notes_after_drop_moves_positions_up_by_dropped_parts(self):
        assert notes_after_drop(NOTES, [True, True, True, True]) == NOTES
        assert notes_after_drop(NOTES, [False, True, True, True]) == [
            [0, "<a>"],
            [2, "<b>"],
        ]


class TestStripping:
    def test_without_note_text_removes_the_working_note(self):
        text = f"{WORKING_NOTE}\n\nTASK A"
        assert without_note_text(text) == "\n\nTASK A"
        assert without_note_text("TASK A") == "TASK A"

    def test_without_note_text_leaves_other_bracketed_text_alone(self):
        text = "keep [User message 1 of 2] and [The user paused your work.]"
        assert without_note_text(text) == text

    def test_without_model_notes_drops_only_the_notes_key(self):
        messages = [
            {"role": "user", "content": "one", "metadata": {MODEL_NOTES_KEY: NOTES}},
            {"role": "user", "content": "two", "metadata": {"keep": 1}},
            {"role": "assistant", "content": "three"},
        ]
        assert without_model_notes(messages) == [
            {"role": "user", "content": "one"},
            {"role": "user", "content": "two", "metadata": {"keep": 1}},
            {"role": "assistant", "content": "three"},
        ]
        assert messages[0]["metadata"] == {MODEL_NOTES_KEY: NOTES}


class TestConversation:
    def _conversation(self):
        conversation = Conversation()
        conversation.append("system", "sys")
        conversation.append("user", "onetwo", metadata={MODEL_NOTES_KEY: NOTES})
        conversation.append(
            "user",
            [FilePart(name="a.txt", content="A"), ImagePart(url="u"), TextPart("end")],
            metadata={MODEL_NOTES_KEY: [[0, "<a>"], [2, "<b>"]]},
        )
        return conversation

    def test_only_a_model_request_shows_the_notes(self):
        conversation = self._conversation()
        plain = conversation.to_messages()
        assert "<a>" not in json.dumps(plain)
        assert conversation.snapshot_messages()[1]["content"] == "onetwo"
        request = conversation.to_messages(model_notes=True)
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

    def test_json_round_trip_keeps_notes_beside_the_same_parts(self):
        # Conversation JSON drops file parts, so later positions move up.
        loaded = Conversation.from_json(self._conversation().to_json())
        request = loaded.to_messages(model_notes=True)
        assert request[1]["content"] == "<a>one<b>two"
        assert [p.get("text", p["type"]) for p in request[2]["content"]] == [
            "<a>",
            "image_url",
            "<b>",
            "end",
        ]

    def test_workspace_notice_next_to_a_noted_message_keeps_both(self):
        conversation = Conversation()
        conversation.append("user", "moved", metadata={"kind": "workspace_moved"})
        conversation.append("user", "onetwo", metadata={MODEL_NOTES_KEY: NOTES})
        assert conversation.to_messages(model_notes=True) == [
            {"role": "user", "content": "moved\n\n<a>one<b>two"}
        ]

    def test_snapshot_keeps_clean_content_and_note_metadata(self):
        snapshot = self._conversation().snapshot_messages()
        assert snapshot[1]["content"] == "onetwo"
        assert snapshot[1]["metadata"] == {MODEL_NOTES_KEY: NOTES}
        assert "metadata" not in self._conversation().to_messages()[1]
