"""Complete messages of a round in place of what was streamed."""

import pytest

from kohakuterrarium.session.history.assistant import (
    project_assistant_rounds,
    replay_assistant_event,
)
from tests.helpers.sessions.log_rows import row


def start(event_id, at=(1, 1), path=()):
    return row(event_id, "assistant_round_start", at, path)


def chunk(event_id, at=(1, 1), path=()):
    return row(event_id, "text_chunk", at, path, content=f"said {event_id}")


def end(event_id, start_id, at=(1, 1), path=(), content="whole", **message):
    message = {"role": "assistant", "content": content, **message}
    fields = {"round_start_event_id": start_id, "message": message}
    return row(event_id, "assistant_message", at, path, **fields)


def types(events):
    return [event["type"] for event in events]


ROUND = ["assistant_message", "assistant_round_display", "assistant_round_end"]


def test_only_the_outcome_of_a_broken_off_answer_is_metadata_of_its_message():
    outcome = {"code": "response_unconfirmed", "retry_safety": "no_retry"}
    kept = {"response_outcome": outcome, "unrelated": "internal", "turn_index": 99}
    event, _ = project_assistant_rounds([start(8), end(9, 8, metadata=kept)])
    shown, sent = [], []
    replay_assistant_event(shown, event, include_metadata=True)
    replay_assistant_event(sent, event, include_metadata=False)
    place = {"event_id": 9, "turn_index": 1, "branch_id": 1}
    message = {"role": "assistant", "content": "whole"}
    assert shown == [{**message, "metadata": {**place, "response_outcome": outcome}}]
    assert sent == [message]


def test_rounds_of_a_turn_take_their_messages_and_keep_every_other_row():
    calls = [{"id": "c1"}]
    events = [
        row(1, "user_message", (1, 1), [], content="q"),
        start(2),
        row(3, "text", (1, 1), [], content="stream"),
        row(4, "assistant_text", (1, 1), [], content="alias"),
        row(5, "assistant_image", (1, 1), [], url="https://img"),
        row(6, "assistant_reasoning", (1, 1), [], reasoning_content="think"),
        row(7, "assistant_tool_calls", (1, 1), [], tool_calls=calls),
        row(8, "tool_call", (1, 1), [], call_id="c1", name="bash"),
        row(9, "tool_result", (1, 1), [], call_id="c1", output="ok"),
        row(10, "activity:tool", (1, 1), [], name="bash"),
        row(11, "processing_start", (1, 1), []),
        end(12, 2, content=[{"type": "text", "text": "a"}], tool_calls=calls, x={}),
        start(13),
        chunk(14),
        end(15, 13, content="b"),
    ]
    out = project_assistant_rounds(events)
    assert [event["event_id"] for event in out] == list(range(1, 16))
    assert types(out) == [
        "user_message",
        "assistant_message",
        *["assistant_round_display"] * 5,
        "tool_call",
        "tool_result",
        "activity:tool",
        "processing_start",
        "assistant_round_end",
        *ROUND,
    ]
    assert [out[at]["canonical_source_event_id"] for at in (1, 12)] == [12, 15]
    assert [out[at]["message"] for at in (1, 12)] == [
        events[at]["message"] for at in (11, 14)
    ]


def test_a_second_pass_changes_nothing_and_no_pass_shares_its_messages():
    said = [{"type": "text", "text": "hello"}]
    events = [start(1), chunk(2), end(3, 1, content=said, extra={"k": "v"})]
    once = project_assistant_rounds(events)
    twice = project_assistant_rounds(once)
    assert types(events) == ["assistant_round_start", "text_chunk", "assistant_message"]
    assert types(once) == ROUND and twice == once

    held = [events[2], once[0], once[2], twice[0], twice[2]]
    for changed in held:
        changed["message"]["content"][0]["text"] = "changed"
        changed["message"]["extra"]["k"] = "changed"
        for other in held:
            if other is not changed:
                assert other["message"]["content"] == [
                    {"type": "text", "text": "hello"}
                ]
                assert other["message"]["extra"] == {"k": "v"}
        changed["message"]["content"][0]["text"] = "hello"
        changed["message"]["extra"]["k"] = "v"


@pytest.mark.parametrize(
    "events",
    [
        pytest.param([], id="nothing"),
        pytest.param([start(1), chunk(2), end(3, 1, at=(1, 2))], id="another-branch"),
        pytest.param(
            [start(1, path=[[0, 1]]), chunk(2), end(3, 1, path=[[0, 2]])],
            id="another-path",
        ),
        pytest.param(
            [start(1), chunk(2), row(3, "user_message", (1, 1), [])], id="broken-off"
        ),
        pytest.param(
            [start(1), chunk(2), row(3, "user_message", (1, 1), []), end(4, 1)],
            id="the-user-wrote-in-between",
        ),
        pytest.param([start(1), chunk(2), end(3, 1), end(4, 1)], id="two-ends"),
        pytest.param([start(1), start(1), chunk(2), end(3, 1)], id="two-starts"),
        pytest.param([start(True), chunk(2), end(3, True)], id="start-is-true"),
        pytest.param([start(0), chunk(2), end(3, 0)], id="start-is-zero"),
        pytest.param([start(7), chunk(8), end(False, 7)], id="end-is-false"),
        pytest.param(
            [start(1), chunk(2), end(3, 1, tool_calls=[{"id": []}])],
            id="malformed-call",
        ),
    ],
)
def test_without_one_clear_message_the_streamed_text_stays(events):
    assert project_assistant_rounds(events) == events


def test_a_round_that_begins_within_another_is_the_only_one_with_a_message():
    events = [start(1), chunk(2), start(3), chunk(4), end(5, 1), end(6, 3)]
    out = project_assistant_rounds(events)
    assert types(out) == [
        "assistant_round_start",
        "text_chunk",
        "assistant_message",
        "assistant_round_display",
        "assistant_message",
        "assistant_round_end",
    ]
    assert out[2]["canonical_source_event_id"] == 6


@pytest.mark.parametrize(
    ("eligible", "replaced"),
    [({1}, False), ({3}, False), (set(), False), ({1, 2, 3}, True)],
)
def test_both_ends_of_a_round_have_to_be_shown(eligible, replaced):
    events = [start(1), chunk(2), end(3, 1)]
    out = project_assistant_rounds(events, eligible_ids=eligible)
    assert types(out) == (ROUND if replaced else types(events))


def test_a_path_read_from_json_equals_one_of_tuples():
    events = [start(1, path=[[0, 1]]), chunk(2), end(3, 1, path=((0, 1),))]
    assert types(project_assistant_rounds(events)) == ROUND


def test_calls_that_the_message_does_not_name_stay_announced():
    announced = row(None, "assistant_tool_calls", tool_calls=[{"id": "textcall"}])
    out = project_assistant_rounds([start(1), announced, end(2, 1)])
    assert out[1] == announced


def test_a_row_with_the_id_of_a_round_does_not_open_it_again():
    events = [start(1), chunk(2), end(3, 1), row(1, "activity:thinking"), chunk(4)]
    assert project_assistant_rounds(events)[3:] == events[3:]


@pytest.mark.parametrize("nested", [False, True])
def test_reading_the_rows_takes_time_in_proportion_to_them(nested):
    class Counted(dict):
        reads = 0

        def get(self, key, default=None):
            Counted.reads += 1
            return super().get(key, default)

    class Path(list):
        def __iter__(self):
            pytest.fail("a path that both ends share was walked")

    path = Path([[0, 1]])

    def reads(rounds):
        starts = [start(n, path=path) for n in range(1, rounds + 1)]
        chunks = [chunk(n + 1000, path=path) for n in range(1, rounds + 1)]
        ends = [end(n + 2000, n, path=path) for n in range(1, rounds + 1)]
        if nested:
            events = [*starts, *chunks, *reversed(ends)]
        else:
            events = [one for three in zip(starts, chunks, ends) for one in three]
        Counted.reads = 0
        out = project_assistant_rounds([Counted(event) for event in events])
        assert types(out).count("assistant_round_end") == (1 if nested else rounds)
        return Counted.reads

    assert 0 < reads(64) < 3 * reads(32)
