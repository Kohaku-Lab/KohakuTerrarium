"""Unit tests for :mod:`kohakuterrarium.session.search.blocks`."""

import pytest

from kohakuterrarium.session.search.block_types import BLOCK_TYPES
from kohakuterrarium.session.search.blocks import (
    TOOL_RESULT_INDEX_CHARS,
    BlockReader,
    Fingerprints,
    _content_to_text,
    event_blocks,
    extract_blocks,
    fingerprint,
)
from kohakuterrarium.session.search.source_events import SourcedEvent


def _read_in_steps(rows):
    """Blocks of ``rows`` read one event per step, each step resuming the cursor."""
    cursor = {"round": 0, "block": 0}
    out = []
    for position, row in enumerate(rows):
        reader = BlockReader("alice", cursor)
        if position:
            reader.skip(rows[position - 1])
        out.extend(reader.read(position, row))
    return out


class TestBlockReader:
    ROWS = [
        {"type": "trigger_fired", "channel": "tasks", "content": "needle"},
        {"type": "text", "content": "reply", "event_id": 8, "ts": 1},
        {"type": "text", "content": "reply", "event_id": 9, "ts": 2},
        {"type": "processing_end", "event_id": 20},
        {"type": "text", "content": "long paragraph " * 25 + "\n\nsecond"},
        {"type": "user_input", "content": "next", "event_id": 30},
    ]

    def test_reading_in_steps_equals_reading_at_once(self):
        whole = extract_blocks("alice", self.ROWS)
        assert _read_in_steps(self.ROWS) == whole
        assert [(b.round_num, b.block_num, b.block_id) for b in whole] == [
            (1, 0, "alice:e0:p0"),
            (1, 1, "alice:e1:p0"),
            (1, 2, "alice:e4:p0"),
            (1, 3, "alice:e4:p1"),
            (2, 0, "alice:e5:p0"),
        ]

    def test_a_round_is_the_recorded_turn_where_there_is_one(self):
        rows = [
            {"type": "user_input", "content": "a", "turn_index": 7},
            {"type": "text", "content": "b", "turn_index": 7},
            {"type": "text", "content": "late answer", "turn_index": 5},
            {"type": "user_input", "content": "c", "turn_index": 8},
        ]
        assert [(b.round_num, b.block_num) for b in _read_in_steps(rows)] == [
            (7, 0),
            (7, 1),
            (5, 0),
            (8, 0),
        ]

    def test_a_stored_event_binds_its_blocks_to_its_row(self):
        row = {"type": "text", "content": "x"}
        (bound,) = extract_blocks("alice", [SourcedEvent(row, "alice:e000004")])
        assert bound.source_ref == "alice:e000004"
        assert bound.source_fingerprint == fingerprint(row)
        (loose,) = extract_blocks("alice", [row])
        assert loose.source_ref == loose.source_fingerprint == ""


class TestFingerprints:
    def test_every_field_and_the_branch_path_count(self):
        path = [[1, 1], [2, 1]]
        event = {"type": "text", "content": "x", "parent_branch_path": path}
        same = {"content": "x", "parent_branch_path": [list(p) for p in path]}
        same["type"] = "text"
        assert fingerprint(event) == fingerprint(same)
        others = [
            {**event, "content": "y"},
            {**event, "parent_branch_path": [[1, 1], [2, 2]]},
            {**event, "parent_branch_path": []},
            {k: v for k, v in event.items() if k != "parent_branch_path"},
        ]
        found = {fingerprint(other) for other in others}
        assert len(found) == 4 and fingerprint(event) not in found

    def test_a_run_of_events_gives_the_same_as_single_events(self):
        shared = [[1, 1]]
        rows = [
            {"type": "text", "content": str(i), "parent_branch_path": path}
            for i, path in enumerate((shared, shared, [[1, 2]], None, shared))
        ]
        run = Fingerprints()
        assert [run.of(row) for row in rows] == [fingerprint(row) for row in rows]


class TestEventTypes:
    def test_sub_agent_task_and_answer(self):
        task = {"type": "subagent_call", "name": "explore", "task": "find the lock"}
        answer = {"type": "subagent_result", "name": "explore", "output": "in lock.py"}
        blocks = extract_blocks("alice", [task, answer])
        assert [(b.block_type, b.tool_name, b.content) for b in blocks] == [
            ("subagent", "explore", "[subagent:explore] find the lock"),
            ("subagent", "explore", "[subagent result:explore] in lock.py"),
        ]
        assert {b.block_type for b in blocks} <= set(BLOCK_TYPES)

    @pytest.mark.parametrize("name", ["search_history", "search_memory"])
    def test_earlier_searches_are_not_history(self, name):
        for kind in ("tool_call", "tool_result"):
            event = {"type": kind, "name": name, "args": {"query": "q"}, "output": "o"}
            assert event_blocks(event) == []
            assert event_blocks({**event, "name": "grep"})


class TestContentToText:
    """Regression coverage for the 500 on memory/search when an event's
    ``content`` is a multimodal list and a caller naively calls
    ``.strip()`` / ``.split()`` on it."""

    def test_string_passthrough(self):
        assert _content_to_text("hello") == "hello"

    def test_empty_string(self):
        assert _content_to_text("") == ""

    def test_none_returns_empty(self):
        assert _content_to_text(None) == ""

    def test_list_of_text_parts(self):
        parts = [
            {"type": "text", "text": "first"},
            {"type": "text", "text": "second"},
        ]
        assert _content_to_text(parts) == "first second"

    def test_list_with_image_part(self):
        parts = [
            {"type": "text", "text": "look at this"},
            {"type": "image_url", "image_url": {"url": "https://x"}},
        ]
        # Image is preserved as a placeholder, not dropped silently.
        assert _content_to_text(parts) == "look at this [image]"

    def test_list_with_file_part(self):
        parts = [{"type": "file", "name": "x.pdf"}]
        assert _content_to_text(parts) == "[file]"

    def test_bare_string_inside_list(self):
        # Some pre-multimodal sessions stored content as ["text"]
        assert _content_to_text(["raw"]) == "raw"

    def test_dict_input_wrapped(self):
        assert _content_to_text({"type": "text", "text": "x"}) == "x"

    def test_other_type_str_fallback(self):
        # Numbers shouldn't crash — get coerced to str.
        assert _content_to_text(42) == "42"


class TestExtractBlocksMultimodal:
    """Regression: ``user_input`` events with multimodal content
    (image attached to a message) used to take down ``index_events`` →
    memory.search with ``'list' object has no attribute 'strip'``.
    """

    def test_multimodal_user_input_is_indexed(self):
        events = [
            {
                "type": "user_input",
                "content": [
                    {"type": "text", "text": "what's in this picture"},
                    {"type": "image_url", "image_url": {"url": "data:..."}},
                ],
                "event_id": 1,
            }
        ]
        # Must not raise.
        blocks = extract_blocks("alice", events)
        assert len(blocks) == 1
        assert blocks[0].block_type == "user"
        assert "what's in this picture" in blocks[0].content
        assert "[image]" in blocks[0].content

    def test_empty_multimodal_input_skipped(self):
        events = [
            {
                "type": "user_input",
                "content": [],
                "event_id": 1,
            }
        ]
        blocks = extract_blocks("alice", events)
        # Empty list flattens to "" which strips to "" → skipped.
        assert blocks == []


class TestExtractBlocks:
    def test_user_input_starts_round(self):
        events = [
            {
                "type": "user_input",
                "content": "find the bug",
                "event_id": 1,
            }
        ]
        blocks = extract_blocks("alice", events)
        assert len(blocks) == 1
        assert blocks[0].block_type == "user"
        assert blocks[0].round_num == 1

    def test_a_mid_turn_user_message_is_indexed_in_the_running_round(self):
        events = [
            {"type": "user_input", "content": "start the job", "event_id": 1},
            {"type": "text_chunk", "content": "working on it", "event_id": 2},
            {
                "type": "user_input_injected",
                "content": [{"type": "text", "text": "also check the logs"}],
                "event_id": 3,
            },
            {"type": "text_chunk", "content": "logs checked", "event_id": 4},
        ]
        blocks = extract_blocks("alice", events)
        assert [(b.block_type, b.content) for b in blocks] == [
            ("user", "start the job"),
            ("text", "working on it"),
            ("user", "also check the logs"),
            ("text", "logs checked"),
        ]
        assert {b.round_num for b in blocks} == {1}
        assert [b.block_num for b in blocks] == [0, 1, 2, 3]

    def test_an_empty_mid_turn_user_message_is_skipped(self):
        events = [
            {"type": "user_input", "content": "q", "event_id": 1},
            {"type": "user_input_injected", "content": "  ", "event_id": 2},
        ]
        assert len(extract_blocks("alice", events)) == 1

    def test_empty_user_input_skipped(self):
        events = [
            {"type": "user_input", "content": "   ", "event_id": 1},
        ]
        blocks = extract_blocks("alice", events)
        assert blocks == []

    def test_a_message_of_another_creature_is_found_and_a_channel_message_once(self):
        text = "[direct from lead] find the needle"
        direct = {
            "type": "inbound_message",
            "event_type": "creature_output",
            "content": text,
        }
        announced = {"type": "trigger_fired", "channel": "ch1", "content": "hay"}
        taken_in = {
            "type": "inbound_message",
            "event_type": "channel_message",
            "content": "hay",
        }
        one_record = {
            "type": "inbound_message",
            "event_type": "channel_message",
            "channel": "ch2",
            "content": "[ch2] ann: straw",
            "notice": {"activity": "trigger_fired", "content": "straw"},
        }
        blocks = extract_blocks("alice", [direct, announced, taken_in, one_record])
        assert [(b.block_type, b.content, b.channel) for b in blocks] == [
            ("channel", text, ""),
            ("channel", "[trigger:ch1] hay", "ch1"),
            ("channel", "[ch2] ann: straw", "ch2"),
        ]

    def test_trigger_fired_creates_round(self):
        events = [
            {
                "type": "trigger_fired",
                "channel": "ch1",
                "content": "ping",
                "event_id": 1,
            }
        ]
        blocks = extract_blocks("alice", events)
        assert len(blocks) == 1
        assert blocks[0].block_type == "channel"
        assert blocks[0].channel == "ch1"
        (plain,) = extract_blocks("alice", [{"type": "trigger_fired", "content": "x"}])
        assert (plain.block_type, plain.channel) == ("trigger", "")

    def test_text_does_not_require_round_opener(self):
        events = [
            {"type": "text", "content": "orphan text", "event_id": 1},
        ]
        blocks = extract_blocks("alice", events)
        assert [b.content for b in blocks] == ["orphan text"]
        assert blocks[0].round_num == 0

    def test_text_chunk_indexed_inside_round(self):
        events = [
            {"type": "user_input", "content": "q", "event_id": 1},
            {"type": "text_chunk", "content": "first reply", "event_id": 2},
        ]
        blocks = extract_blocks("alice", events)
        # 1 user + 1 text block.
        types = [b.block_type for b in blocks]
        assert "user" in types
        assert "text" in types

    def test_coalesced_segment_indexes_as_one_whole_block(self):
        # UXI-02: streamed text is now stored as ONE text_chunk per
        # segment, so a whole assistant reply embeds as a single block
        # instead of one fragment per streamed chunk (which fractured
        # embeddings across former chunk boundaries).
        events = [
            {"type": "user_input", "content": "q", "event_id": 1},
            {
                "type": "text_chunk",
                "content": "Hello, world! Here is the complete answer.",
                "event_id": 2,
            },
        ]
        blocks = extract_blocks("alice", events)
        text_blocks = [b for b in blocks if b.block_type == "text"]
        assert len(text_blocks) == 1
        assert text_blocks[0].content == "Hello, world! Here is the complete answer."

    def test_long_text_splits_on_double_newline(self):
        long_text = "para1\n\n" + ("y" * 350) + "\n\n" + "para3"
        events = [
            {"type": "user_input", "content": "q", "event_id": 1},
            {"type": "text", "content": long_text, "event_id": 2},
        ]
        blocks = extract_blocks("alice", events)
        text_blocks = [b for b in blocks if b.block_type == "text"]
        assert len(text_blocks) == 3

    def test_tool_call_indexed(self):
        events = [
            {"type": "user_input", "content": "q", "event_id": 1},
            {
                "type": "tool_call",
                "name": "bash",
                "args": {"cmd": "ls"},
                "event_id": 2,
            },
        ]
        blocks = extract_blocks("alice", events)
        tool_blocks = [b for b in blocks if b.block_type == "tool_call"]
        assert len(tool_blocks) == 1
        assert tool_blocks[0].tool_name == "bash"
        assert "cmd=ls" in tool_blocks[0].content

    def test_tool_result_indexed(self):
        events = [
            {"type": "user_input", "content": "q", "event_id": 1},
            {
                "type": "tool_result",
                "name": "bash",
                "output": "this is the output of the tool call",
                "event_id": 2,
            },
        ]
        blocks = extract_blocks("alice", events)
        tool_blocks = [b for b in blocks if b.block_type == "tool_result"]
        assert len(tool_blocks) == 1
        assert "output" in tool_blocks[0].content

    def test_short_tool_result_indexed(self):
        events = [
            {"type": "user_input", "content": "q", "event_id": 1},
            {
                "type": "tool_result",
                "name": "x",
                "output": "ok",
                "event_id": 2,
            },
        ]
        blocks = extract_blocks("alice", events)
        tool_blocks = [b for b in blocks if b.block_type == "tool_result"]
        assert [b.content for b in tool_blocks] == ["[result:x] ok"]

    @pytest.mark.parametrize("output,error", [("", ""), (" ", "  "), ("", None)])
    def test_empty_tool_result_not_indexed_regardless_of_name(self, output, error):
        events = [
            {
                "type": "tool_result",
                "name": "very_long_empty_tool_name",
                "output": output,
                "error": error,
                "event_id": 1,
            }
        ]
        assert extract_blocks("alice", events) == []

    def test_identical_error_and_output_only_projected_once(self):
        events = [
            {
                "type": "tool_result",
                "name": "bash",
                "output": "EACCES",
                "error": "EACCES",
                "event_id": 1,
            }
        ]
        assert [b.content for b in extract_blocks("alice", events)] == [
            "[result:bash] EACCES"
        ]

    def test_large_tool_result_indexed_beyond_old_2000_cap(self):
        # Elided tool results (≤256KB) must stay recoverable: the index cap
        # covers far more than the historical 2000-char truncation.

        big = (
            "needle-at-tail "
            + "z" * (TOOL_RESULT_INDEX_CHARS - 50)
            + " unique-tail-marker"
        )
        events = [
            {"type": "user_input", "content": "q", "event_id": 1},
            {
                "type": "tool_result",
                "name": "bash",
                "output": big,
                "event_id": 2,
            },
        ]
        blocks = extract_blocks("alice", events)
        tool_blocks = [b for b in blocks if b.block_type == "tool_result"]
        assert len(tool_blocks) == 1
        assert "unique-tail-marker" in tool_blocks[0].content

    def test_processing_end_does_not_end_content_eligibility(self):
        events = [
            {"type": "user_input", "content": "q", "event_id": 1},
            {"type": "processing_end", "event_id": 2},
            {"type": "text", "content": "post round", "event_id": 3},
        ]
        blocks = extract_blocks("alice", events)
        types = [b.block_type for b in blocks]
        assert types == ["user", "text"]
