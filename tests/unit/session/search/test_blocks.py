"""Unit tests for :mod:`kohakuterrarium.session.search.blocks`."""

import pytest

from kohakuterrarium.session.search.blocks import (
    TOOL_RESULT_INDEX_CHARS,
    BlockReader,
    Fingerprints,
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


TEXT = {"type": "text", "text": "look"}
IMAGE = {"type": "image_url", "image_url": {"url": "data:..."}}


@pytest.mark.parametrize(
    "content, text",
    [
        ("hello", "hello"),
        ([TEXT, {"type": "text", "text": "here"}], "look here"),
        ([TEXT, IMAGE], "look [image]"),
        ([{"type": "file", "name": "x.pdf"}], "[file]"),
        (["raw"], "raw"),
        (TEXT, "look"),
        (42, "42"),
        ("   ", None),
        ([], None),
        (None, None),
    ],
)
@pytest.mark.parametrize("kind", ["user_input", "user_input_injected"])
def test_a_message_of_any_shape_becomes_text(kind, content, text):
    blocks = extract_blocks("alice", [{"type": kind, "content": content}])
    expected = [] if text is None else [("user", text)]
    assert [(b.block_type, b.content) for b in blocks] == expected


def event(kind, **fields):
    return {"type": kind, **fields}


def of_others(kind, content, **fields):
    return event("inbound_message", event_type=kind, content=content, **fields)


@pytest.mark.parametrize(
    "found, blocks",
    [
        (event("trigger_fired", content="x"), [("trigger", "x", "", "")]),
        (
            event("trigger_fired", channel="ch1", content="hay"),
            [("channel", "[trigger:ch1] hay", "", "ch1")],
        ),
        (of_others("channel_message", "hay"), []),
        (
            of_others("channel_message", "ann: straw", channel="ch2", notice={"a": 1}),
            [("channel", "ann: straw", "", "ch2")],
        ),
        (
            of_others("creature_output", "[direct from lead] find"),
            [("channel", "[direct from lead] find", "", "")],
        ),
        (
            event("text_chunk", content="One.\n\nTwo."),
            [("text", "One.\n\nTwo.", "", "")],
        ),
        (
            event("text", content=f"one\n\n{'y' * 350}\n\nthree"),
            [
                ("text", "one", "", ""),
                ("text", "y" * 350, "", ""),
                ("text", "three", "", ""),
            ],
        ),
        (
            event("tool_call", name="bash", args={"cmd": "ls", "_tool_call_id": "c"}),
            [("tool_call", "[tool:bash] cmd=ls", "bash", "")],
        ),
        (
            event("tool_result", name="x", output="ok"),
            [("tool_result", "[result:x] ok", "x", "")],
        ),
        (
            event("tool_result", name="x", output="part", error="late"),
            [("tool_result", "[result:x] late\npart", "x", "")],
        ),
        (
            event("tool_result", name="x", output="EACCES", error="EACCES"),
            [("tool_result", "[result:x] EACCES", "x", "")],
        ),
        (event("tool_result", name="x", output=" ", error=None), []),
        (
            event("subagent_call", name="explore", task="find it"),
            [("subagent", "[subagent:explore] find it", "explore", "")],
        ),
        (
            event("subagent_result", name="explore", output="in lock.py"),
            [("subagent", "[subagent result:explore] in lock.py", "explore", "")],
        ),
        (event("processing_end"), []),
    ],
    ids=[
        "trigger",
        "channel",
        "channel-taken-in",
        "channel-in-one-record",
        "direct",
        "short-text",
        "long-text",
        "call",
        "result",
        "error-and-output",
        "error-repeated",
        "empty-result",
        "sub-agent",
        "sub-agent-answer",
        "no-words",
    ],
)
def test_what_can_be_found_of_an_event(found, blocks):
    assert [
        (b.block_type, b.content, b.tool_name, b.channel) for b in event_blocks(found)
    ] == blocks


@pytest.mark.parametrize("name", ["search_history", "search_memory"])
def test_earlier_searches_are_not_history(name):
    for kind in ("tool_call", "tool_result"):
        assert event_blocks(event(kind, name=name, args={"q": "q"}, output="o")) == []


def test_the_end_of_a_long_result_can_be_found():
    output = "z" * (TOOL_RESULT_INDEX_CHARS - 50) + " tail-marker"
    (block,) = event_blocks(event("tool_result", name="bash", output=output))
    assert block.content.endswith("tail-marker")


def test_a_message_sent_mid_turn_belongs_to_the_running_round():
    rows = [
        event("text", content="before any round"),
        event("user_input", content="start"),
        event("user_input_injected", content="also this"),
        event("processing_end"),
        event("text", content="done"),
    ]
    assert [(b.round_num, b.block_num) for b in _read_in_steps(rows)] == [
        (0, 0),
        (1, 0),
        (1, 1),
        (1, 2),
    ]
