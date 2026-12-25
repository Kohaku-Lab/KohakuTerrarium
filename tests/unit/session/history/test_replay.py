"""What the model reads again from the records of a session."""

import pytest

from kohakuterrarium.core.jobs.job import USER_STOPPED
from kohakuterrarium.session.history.replay import (
    dedupe_adjacent_duplicate_events,
    normalize_resumable_events,
    normalize_tool_call_events,
    replay_conversation,
)
from tests.helpers.sessions.log_rows import exchange, row


def said(messages):
    return [(message["role"], message["content"]) for message in messages]


def call(call_id, name="echo", arguments="{}"):
    function = {"name": name, "arguments": arguments}
    return {"id": call_id, "type": "function", "function": function}


def result(output="", **fields):
    """The only message that a tool result alone replays to."""
    (message,) = replay_conversation(
        [row(None, "tool_result", output=output, **fields)]
    )
    return message


PNG = {"type": "image_url", "image_url": {"url": "data:image/png;base64,YQ=="}}
TEXT = {"type": "text", "text": "partial"}


# ── Rows that become messages ─────────────────────────────────────


@pytest.mark.parametrize(
    ("rows", "messages"),
    [
        pytest.param([], [], id="nothing"),
        pytest.param(
            [
                row(0, "system_prompt_set", content="be nice"),
                row(1, "text_chunk", content="Hel"),
                row(2, "token_usage", tokens=100),
                row(3, "text_chunk", content="lo"),
                row(4, "mystery", content="junk"),
                row(5, "user_message", content="next"),
            ],
            [
                {"role": "system", "content": "be nice"},
                {"role": "assistant", "content": "Hello"},
                {"role": "user", "content": "next"},
            ],
            id="text-is-joined-and-unknown-rows-left-out",
        ),
        pytest.param(
            [
                row(0, "text_chunk", content="ok"),
                row(1, "assistant_tool_calls", tool_calls=[call("c1")]),
                row(2, "tool_result", output="r", call_id="c1", name="echo"),
            ],
            [
                {"role": "assistant", "content": "ok", "tool_calls": [call("c1")]},
                {"role": "tool", "content": "r", "tool_call_id": "c1", "name": "echo"},
            ],
            id="calls-join-the-text-before-them",
        ),
        pytest.param(
            [
                row(1, "assistant_round_start"),
                row(
                    2,
                    "assistant_message",
                    round_start_event_id=1,
                    message={"role": "assistant", "content": "a", "tool_calls": None},
                ),
            ],
            [{"role": "assistant", "content": "a", "tool_calls": None}],
            id="a-complete-message-without-calls",
        ),
    ],
)
def test_rows_become_messages(rows, messages):
    assert replay_conversation(normalize_tool_call_events(rows)) == messages


def test_images_recorded_before_complete_messages_keep_their_place():
    (message,) = replay_conversation(
        [
            row(None, "text_chunk", content="before"),
            row(
                None,
                "assistant_image",
                url="https://images.invalid/a.png",
                detail="high",
                source_name="a.png",
                source_type="generated",
            ),
            row(None, "text_chunk", content="after"),
        ]
    )
    assert message["content"] == [
        {"type": "text", "text": "before"},
        {
            "type": "image_url",
            "image_url": {"url": "https://images.invalid/a.png", "detail": "high"},
            "meta": {"source_name": "a.png", "source_type": "generated"},
        },
        {"type": "text", "text": "after"},
    ]


def test_the_image_of_a_broken_off_round_is_not_put_into_the_answer_before_it():
    answer = {"role": "assistant", "content": "A"}
    messages = replay_conversation(
        [
            row(1, "assistant_round_start"),
            row(2, "assistant_message", round_start_event_id=1, message=answer),
            row(3, "assistant_round_start"),
            row(4, "assistant_image", url="https://images.invalid/B"),
        ]
    )
    assert len(messages) == 2 and messages[0] == answer
    assert messages[1]["content"][0]["image_url"]["url"] == "https://images.invalid/B"


@pytest.mark.parametrize(
    "state",
    [
        {
            "reasoning_content": "think",
            "_kt_assistant_segments": [{"type": "reasoning", "text": "think"}],
        },
        {"_kt_tool_call_extra": {"call-1": {"google": {"thought_signature": "sig"}}}},
    ],
    ids=["reasoning", "signature"],
)
def test_what_the_provider_wants_back_joins_the_answer_before_it(state):
    rows = [
        *exchange(1, (1, 1), [], "1"),
        row(3, "assistant_reasoning", (1, 1), **state),
    ]
    answer = {"role": "assistant", "content": "R1", **state}
    assert replay_conversation(rows)[-1] == answer


@pytest.mark.parametrize(
    ("turns", "kept"), [((1, 1), [1]), ((1, 2), [1, 2])], ids=["copied", "said-again"]
)
def test_a_turn_has_one_message_of_the_user(turns, kept):
    rows = [
        row(n, "user_message", (turn, 1), content="again")
        for n, turn in enumerate(turns, 1)
    ]
    rows.insert(1, row(9, "processing_start", (1, 1)))
    messages = replay_conversation(rows, include_metadata=True)
    assert [message["metadata"]["turn_index"] for message in messages] == kept


@pytest.mark.parametrize(
    ("injected", "content"),
    [
        (["also check X"], "also check X"),
        (["one", "two"], "one\n\ntwo"),
        (
            ["look", [PNG]],
            [{"type": "text", "text": "look"}, {"type": "text", "text": "\n\n"}, PNG],
        ),
    ],
    ids=["one", "two-in-a-row", "with-a-picture"],
)
def test_messages_during_a_turn_stand_where_they_were_read(injected, content):
    rows = [
        *exchange(1, (1, 1), [], "1"),
        *(
            row(10 + n, "user_input_injected", (1, 1), content=one)
            for n, one in enumerate(injected)
        ),
        row(20, "assistant_round_start"),
        row(21, "text_chunk", content="noted"),
    ]
    assert said(replay_conversation(rows)) == [
        ("user", "U1"),
        ("assistant", "R1"),
        ("user", content),
        ("assistant", "noted"),
    ]


# ── Tool results ──────────────────────────────────────────────────

CANCELLED = f"Cancelled: {USER_STOPPED}"
INTERRUPTED = f"Interrupted: {USER_STOPPED}"
MISSING = "File not found: a.txt"


@pytest.mark.parametrize(
    ("fields", "content"),
    [
        ({"cancelled": True}, CANCELLED),
        ({"cancelled": True, "output": "partial"}, f"{CANCELLED}\npartial"),
        ({"interrupted": True}, INTERRUPTED),
        ({"interrupted": True, "error": "Out of time."}, "Interrupted: Out of time."),
        ({"final_state": "cancelled"}, CANCELLED),
        (
            {"final_state": "INTERRUPTED", "output": [TEXT]},
            [{"type": "text", "text": f"{INTERRUPTED}\n"}, TEXT],
        ),
        ({"error": MISSING, "final_state": "error"}, f"Error: {MISSING}"),
        ({"error": MISSING, "output": "partial"}, f"Error: {MISSING}\npartial"),
        (
            {"error": MISSING, "output": [TEXT]},
            [{"type": "text", "text": f"Error: {MISSING}\n"}, TEXT],
        ),
        ({"output": [TEXT, PNG]}, [TEXT, PNG]),
    ],
)
def test_a_tool_result_says_how_the_call_ended(fields, content):
    assert result(call_id="job1", name="work", **fields)["content"] == content


@pytest.mark.parametrize(
    ("name", "call_id", "clean"),
    [
        ("group_status", "c1", "group_status"),
        ("bash[ff6427]", "bash_ff642767", "bash"),
        ("", "grep_1234abcd", "grep"),
        (None, "", ""),
        (123, "", ""),
    ],
)
def test_the_name_of_a_tool_is_one_that_providers_take(name, call_id, clean):
    message = result("r", call_id=call_id, name=name)
    assert (message["name"], message["tool_call_id"]) == (clean, call_id)


def test_two_calls_with_one_provider_id_keep_their_own_results():
    rows = []
    for job, output in (("job1", "one"), ("job2", "two")):
        rows += [
            row(None, "tool_call", call_id=job, tool_call_id="shared", name="echo"),
            row(None, "assistant_tool_calls", tool_calls=[call("shared")]),
            row(None, "tool_result", call_id=job, output=output),
        ]
    results = [m for m in replay_conversation(rows) if m["role"] == "tool"]
    assert [(m["tool_call_id"], m["content"]) for m in results] == [
        ("shared", "one"),
        ("shared", "two"),
    ]


# ── Complete messages of a round, and compaction ──────────────────


def tool_round(first_id, at, path, name):
    """A question and a round with one call, and the messages they stand for."""
    complete = {
        "role": "assistant",
        "content": [
            {"type": "text", "text": f"{name} after the plugins"},
            {**PNG, "extension": {"keep": True}},
            {"type": "file", "file": {"name": "out.txt", "content": name}},
        ],
        "provider_extension": {"token": name},
        "tool_calls": [call(f"c_{name}")],
    }
    output = [{"type": "text", "text": f"{name} result"}]
    rows = [
        ("user_message", {"content": f"{name}?"}),
        ("assistant_round_start", {}),
        ("text_chunk", {"content": "before the plugins"}),
        ("assistant_image", {"url": "https://display.invalid/image"}),
        ("tool_call", {"call_id": f"c_{name}", "name": "echo", "args": {}}),
        ("tool_result", {"call_id": f"c_{name}", "name": "echo", "output": output}),
        ("assistant_message", {"round_start_event_id": first_id + 1}),
    ]
    rows[-1][1]["message"] = complete
    messages = [
        {"role": "user", "content": f"{name}?"},
        complete,
        {
            "role": "tool",
            "content": output,
            "tool_call_id": f"c_{name}",
            "name": "echo",
        },
    ]
    events = [
        row(first_id + n, kind, at, path, **fields)
        for n, (kind, fields) in enumerate(rows)
    ]
    return events, messages


def test_the_complete_message_stands_before_a_result_that_came_earlier():
    first, old = tool_round(1, (1, 1), [], "old")
    second, live = tool_round(8, (2, 1), [(1, 1)], "live")
    rows = [*first, *second]
    for events in (rows, normalize_tool_call_events(rows)):
        assert replay_conversation(events) == [*old, *live]

    rows.append(
        row(
            15,
            "compact_complete",
            (2, 1),
            [(1, 1)],
            summary="what happened",
            round=1,
            replaced_from_event_id=1,
            replaced_to_event_id=7,
            compact_path=[[1, 1]],
            compact_source_path=[[1, 1]],
            compact_result_event_ids=[6],
        )
    )
    header = "[Previous context summary (compact round 1)]\n\n"
    summary = {"role": "assistant", "content": f"{header}what happened"}
    for events in (rows, normalize_tool_call_events(rows)):
        assert replay_conversation(events) == [summary, *live]


@pytest.mark.parametrize(
    "message",
    [
        None,
        {},
        {"role": "user", "content": "wrong"},
        {"role": "assistant", "content": 123},
        {"role": "assistant", "content": "x", "tool_calls": "wrong"},
    ],
)
def test_a_malformed_complete_message_leaves_what_was_streamed(message):
    rows = [
        row(1, "assistant_round_start"),
        row(2, "text_chunk", content="streamed"),
        row(3, "assistant_message", round_start_event_id=1, message=message),
    ]
    assert said(replay_conversation(normalize_tool_call_events(rows))) == [
        ("assistant", "streamed")
    ]


def summary(event_id, text, first, last, path=None, kind="compact_complete"):
    """A compaction that put ``text`` in place of the events ``first`` to ``last``."""
    field = "summary" if kind == "compact_complete" else "summary_text"
    fields = {} if path is None else {"compact_path": [list(pair) for pair in path]}
    return row(
        event_id,
        kind,
        replaced_from_event_id=first,
        replaced_to_event_id=last,
        **{field: text},
        **fields,
    )


def line(turns):
    """One exchange per turn on one branch, with two events each."""
    rows = []
    for turn in range(1, turns + 1):
        path = [(t, 1) for t in range(1, turn)]
        rows += exchange(2 * turn - 1, (turn, 1), path, turn)
    return rows


@pytest.mark.parametrize(
    ("summaries", "contents"),
    [
        ([summary(9, "[S]", 1, 4)], ["[S]", "U3", "R3", "U4", "R4"]),
        (
            [
                summary(9, "[first]", 1, 2, [(1, 1)]),
                summary(10, "[second]", 1, 6, [(1, 1), (2, 1), (3, 1)]),
            ],
            ["[second]", "U4", "R4"],
        ),
        (
            [
                summary(9, "[old]", 1, 2, kind="compact_replace"),
                summary(10, "[new]", 1, 6, [(1, 1), (2, 1), (3, 1)]),
            ],
            ["[new]", "U4", "R4"],
        ),
        (
            [
                summary(9, "[S]", 1, 4, [(1, 1), (2, 1)]),
                row(10, "compact_start", (2, 1), round=1),
                summary(11, "[S]", 1, 4, [(1, 1), (2, 1)]),
            ],
            ["[S]", "U3", "R3", "U4", "R4"],
        ),
    ],
    ids=["without-a-path", "a-later-round", "after-an-imported-one", "recorded-twice"],
)
def test_one_summary_stands_for_what_it_replaced(summaries, contents):
    messages = replay_conversation([*line(4), *summaries])
    assert [message["content"] for message in messages] == contents
    assert messages[0]["role"] == "assistant"


@pytest.mark.parametrize("kind", ["compact_replace", "compact_complete"])
def test_a_summary_replaces_nothing_on_another_branch(kind):
    rows = [
        *exchange(1, (1, 1), [], "1"),
        *exchange(3, (2, 1), [(1, 1)], "2a"),
        *exchange(5, (3, 1), [(1, 1), (2, 1)], "3a"),
        *exchange(7, (2, 2), [(1, 1)], "2b"),
        *exchange(9, (3, 2), [(1, 1), (2, 2)], "3b"),
    ]

    def shown(compaction, view):
        messages = replay_conversation([*rows, compaction], branch_view=view)
        return [message["content"] for message in messages]

    first, second = {1: 1, 2: 1, 3: 1}, {1: 1, 2: 2, 3: 2}
    whole = ["U1", "R1", "U2a", "R2a", "U3a", "R3a"]
    of_second = summary(11, "[S]", 1, 8, [(1, 1), (2, 2)], kind)
    assert shown(of_second, first) == whole
    assert shown(of_second, second) == ["[S]", "U3b", "R3b"]
    # A summary of one turn stands behind what came before that turn.
    of_one_turn = summary(11, "[S]", 7, 8, [(2, 2)], kind)
    assert shown(of_one_turn, first) == whole
    assert shown(of_one_turn, second) == ["U1", "R1", "[S]", "U3b", "R3b"]


def test_branches_that_were_both_compacted_show_their_own_summary():
    shared = [(1, 1), (2, 1)]
    rows = [
        *exchange(1, (1, 1), [], "1"),
        *exchange(3, (2, 1), [(1, 1)], "2"),
        *exchange(5, (3, 1), shared, "3a"),
        summary(7, "[S1]", 1, 4, [*shared, (3, 1)]),
        *exchange(8, (3, 2), shared, "3b"),
        *exchange(10, (4, 2), [*shared, (3, 2)], "4b"),
        summary(12, "[S2]", 1, 9, [*shared, (3, 2), (4, 2)]),
    ]
    for view, contents in (
        ({3: 1}, ["[S1]", "U3a", "R3a"]),
        ({3: 2, 4: 2}, ["[S2]", "U4b", "R4b"]),
    ):
        messages = replay_conversation(rows, branch_view=view)
        assert [message["content"] for message in messages] == contents


def test_a_summary_stands_where_the_replaced_turns_began():
    """Turn 3 was not replaced, though its events lie between those that were."""
    rows = [
        *exchange(1, (1, 2), None, 1),
        *exchange(3, (2, 2), None, 2),
        *exchange(5, (3, 3), None, 3),
        *exchange(7, (4, 2), None, 4),
        *exchange(9, (5, 2), None, 5),
        summary(11, "[another branch]", 1, 6, [(1, 1), (2, 1), (3, 1)]),
        summary(12, "[S]", 3, 8, [(2, 2), (4, 2)]),
    ]
    messages = replay_conversation(rows, branch_view={1: 2, 2: 2, 3: 3, 4: 2, 5: 2})
    assert [message["content"] for message in messages] == [
        "U1",
        "R1",
        "[S]",
        "U3",
        "R3",
        "U5",
        "R5",
    ]


# ── Rows that were stored twice ───────────────────────────────────


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [
        ({"event_id": 1, "ts": 1.0, "n": "a"}, {"event_id": 2, "n": "a"}, True),
        ({"n": "a"}, {"n": "b"}, False),
        ({"n": 1}, {"n": 1.0}, True),
        ({"n": 1}, {"n": True}, True),
        ({"n": {"k": [1, 2]}}, {"n": {"k": [1, 2]}}, True),
        ({"n": [1]}, {"n": [1.0]}, False),
        ({"n": [1]}, {"n": [True]}, False),
        ({"n": [1, 2]}, {"n": (1, 2)}, False),
        ({"n": {"a": 1, "b": 2}}, {"n": {"b": 2, "a": 1}}, True),
        ({"n": None}, {}, False),
        ({}, {"n": None}, False),
        ({"n": 1, "m": 2}, {"m": 2, "n": 1}, True),
        ({"n": 1, "m": 2}, {"n": 1, "k": 2}, False),
        ({"n": float("nan")}, {"n": float("nan")}, False),
    ],
)
def test_a_row_that_records_the_same_as_the_one_before_it_is_left_out(one, other, same):
    between = {"n": "something else"}
    assert dedupe_adjacent_duplicate_events([one, other, between, one]) == (
        [one, between, one] if same else [one, other, between, one]
    )


def test_neighbours_with_a_long_path_are_compared_without_encoding_it():
    class Pair:
        encoded = 0

        def __str__(self):
            Pair.encoded += 1
            return "pair"

    path = [Pair() for _ in range(400)]
    rows = [row(n, "text_chunk", (400, 1), path, content=f"c{n}") for n in range(50)]
    copied = [{**one, "parent_branch_path": list(path)} for one in rows]
    assert dedupe_adjacent_duplicate_events(rows) == rows
    assert dedupe_adjacent_duplicate_events(copied) == copied
    assert Pair.encoded == 0
    assert dedupe_adjacent_duplicate_events([rows[0], copied[0]]) == rows[:1]
    assert Pair.encoded > 0


# ── Calls without an announcement, and work that never ended ──────


def announced(rows):
    """The calls that each announcement names, and where it stands among the rows."""
    return [
        (n, [one["id"] for one in event["tool_calls"]])
        for n, event in enumerate(rows)
        if event["type"] == "assistant_tool_calls"
    ]


BASH = {"call_id": "c1", "name": "bash", "args": {"cmd": "ls"}}


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        pytest.param(
            [
                row(None, "user_message", content="go"),
                row(None, "tool_call", **BASH),
                row(None, "tool_result", **BASH, output="ok"),
            ],
            [(2, ["c1"])],
            id="before-the-result",
        ),
        pytest.param(
            [
                row(None, "assistant_tool_calls", tool_calls=[call("c1", "bash")]),
                row(None, "tool_call", **BASH),
                row(None, "tool_result", **BASH, output="ok"),
            ],
            [(0, ["c1"])],
            id="not-a-second-time",
        ),
        pytest.param(
            [
                row(None, "tool_call", **BASH),
                row(None, "subagent_call", job_id="s1", name="explore", task="look"),
                row(None, "tool_call", call_id="c2", name="read"),
                row(None, "tool_result", **BASH, output="ok"),
                row(None, "tool_result", call_id="c2", name="read", output="text"),
                row(None, "subagent_result", job_id="s1", output="done"),
            ],
            [(3, ["c1", "c2"])],
            id="one-for-calls-around-a-sub-agent",
        ),
    ],
)
def test_calls_are_announced_once_before_their_results(rows, expected):
    normalized = normalize_resumable_events(rows)
    assert announced(normalized) == expected
    messages = replay_conversation(normalized)
    names = {one["id"] for m in messages for one in m.get("tool_calls") or ()}
    results = [m for m in messages if m["role"] == "tool"]
    # A sub-agent that no answer called has a result without a call.
    assert names == {m["tool_call_id"] for m in results} - {"s1"}
    assert messages[messages.index(results[0]) - 1].get("tool_calls")


@pytest.mark.parametrize(
    "normalize", [normalize_tool_call_events, normalize_resumable_events]
)
def test_an_announced_call_is_the_one_the_provider_made(normalize):
    exact = '{"query": "exact", "_option": true}'
    label = {"name": "web_search[abc123]", "call_id": "web_search_abc123ff"}
    rows = [
        row(None, "user_message", content="go"),
        row(
            None,
            "tool_call",
            **label,
            tool_call_id="call_provider_1",
            tool_call_arguments=exact,
            args={"query": "exact"},
        ),
        row(None, "tool_result", **label, output="found"),
    ]
    _, asked, answered = replay_conversation(normalize(rows))
    assert asked["tool_calls"] == [call("call_provider_1", "web_search", exact)]
    assert answered["tool_call_id"] == "call_provider_1"
    assert answered["name"] == "web_search"


SUBAGENT = {"job_id": "j1", "name": "explore"}


@pytest.mark.parametrize(
    ("rows", "live", "ended"),
    [
        ([row(None, "tool_call", **BASH)], None, [("tool_result", "c1")]),
        ([row(None, "tool_call", **BASH)], {"c1"}, []),
        (
            [
                row(None, "tool_call", **BASH),
                row(None, "tool_result", **BASH, output="ok"),
            ],
            None,
            [],
        ),
        (
            [row(None, "subagent_call", **SUBAGENT, task="find x")],
            None,
            [("subagent_result", "j1")],
        ),
        ([row(None, "subagent_call", **SUBAGENT)], {"j1"}, []),
        (
            [
                row(None, "subagent_call", **SUBAGENT),
                row(None, "subagent_result", **SUBAGENT, output="ok"),
            ],
            None,
            [],
        ),
    ],
    ids=[
        "tool-broken-off",
        "tool-still-runs",
        "tool-finished",
        "sub-agent-broken-off",
        "sub-agent-still-runs",
        "sub-agent-finished",
    ],
)
def test_work_that_neither_ended_nor_runs_was_interrupted(rows, live, ended):
    before = [dict(event) for event in rows]
    normalized = normalize_resumable_events(rows, live_job_ids=live)
    added = [event for event in normalized if event.get("interrupted")]
    assert [(event["type"], event["job_id"]) for event in added] == ended
    assert all(event["error"] for event in added)
    assert [event for event in normalized if event in before] == before == rows


def test_live_history_does_not_end_a_call_that_still_runs():
    rows = [row(None, "tool_call", **BASH)]
    normalized = normalize_tool_call_events(rows)
    assert rows == [row(None, "tool_call", **BASH)]
    assert [event["type"] for event in normalized] == [
        "tool_call",
        "assistant_tool_calls",
    ]


@pytest.mark.parametrize("told", [True, False], ids=["told", "older"])
def test_the_model_finds_its_two_calls_of_one_sub_agent_with_their_answers(told):
    """Fault: a call without its id gets the answer of the other, or none."""
    place = {"turn_index": 1, "branch_id": 1}
    calls = [
        {
            "id": f"call_{n}",
            "type": "function",
            "function": {"name": "explore", "arguments": f'{{"task": "t{n}"}}'},
        }
        for n in (1, 2)
    ]
    rows = [
        {"type": "user_message", "content": "go"},
        *(
            {
                "type": "subagent_call",
                "name": "explore",
                "task": f"t{n}",
                "job_id": f"agent_explore_{n}",
            }
            for n in (1, 2)
        ),
        {"type": "assistant_tool_calls", "content": "", "tool_calls": calls},
    ]
    for n in (2, 1):
        job, answer = f"agent_explore_{n}", f"answer {n}"
        rows.append(
            {
                "type": "subagent_result",
                "name": "explore",
                "job_id": job,
                "output": answer,
                "success": True,
            }
        )
        if told:
            rows.append(
                {
                    "type": "job_told",
                    "role": "tool",
                    "content": answer,
                    "metadata": {},
                    "jobs": [job],
                    "running": [],
                    "tool_call_id": f"call_{n}",
                    "name": "explore",
                }
            )
    events = [{"event_id": i, **place, **row} for i, row in enumerate(rows, 1)]
    for as_told in (True, False):
        messages = replay_conversation(events, as_told=as_told)
        assert [call["id"] for m in messages for call in m.get("tool_calls") or ()] == [
            "call_1",
            "call_2",
        ]
        answers = {
            m["tool_call_id"]: m["content"] for m in messages if m["role"] == "tool"
        }
        assert answers == {"call_1": "answer 1", "call_2": "answer 2"}


@pytest.mark.parametrize("kind", ["tool", "subagent"])
def test_a_result_that_came_during_the_next_answer_follows_its_call(kind):
    """Fault: a kill before the result was told loses it, and its call with it."""
    place = {"turn_index": 1, "branch_id": 1}
    named = {"name": "helper", "call_id" if kind == "tool" else "job_id": "helper_1"}
    called = {"name": "helper", "arguments": "{}"}
    calls = [{"id": "call_1", "type": "function", "function": called}]
    rows = [
        {"type": "user_message", "content": "go"},
        {"type": f"{kind}_call", **named, "tool_call_id": "call_1"},
        {"type": "assistant_tool_calls", "content": "", "tool_calls": calls},
        {
            "type": "job_told",
            "role": "tool",
            "content": "helper runs in the background.",
            "metadata": {},
            "jobs": [],
            "running": ["helper_1"],
            "tool_call_id": "call_1",
            "name": "helper",
        },
        {"type": "assistant_round_start"},
        {"type": "text_chunk", "content": "Meanwhile"},
        {"type": f"{kind}_result", **named, "output": "found it"},
    ]
    events = [{"event_id": i, **place, **row} for i, row in enumerate(rows, 1)]
    asked, call, result, text = replay_conversation(
        events, include_metadata=True, as_told=True
    )
    assert (asked["content"], text["content"]) == ("go", "Meanwhile")
    assert [one["id"] for one in call["tool_calls"]] == ["call_1"]
    assert (result["tool_call_id"], result["content"]) == ("call_1", "found it")
    assert result["metadata"]["result_event_id"] == 7


@pytest.mark.parametrize("word", [True, False], ids=["next answer", "same answer"])
@pytest.mark.parametrize("kind", ["tool", "subagent"])
def test_a_result_that_was_not_told_in_a_text_format_is_told_by_itself(kind, word):
    """Fault: a kill before the result was told loses it, as no answer holds its call."""
    place = {"turn_index": 1, "branch_id": 1}
    named = {"name": "helper", "call_id" if kind == "tool" else "job_id": "helper_1"}
    other = {"name": "echo", "call_id": "echo_1"}
    said = "[/helper]\nlook\n[helper/]"
    runs = {
        "type": "job_told",
        "role": "user",
        "content": "helper runs in the background.",
        "metadata": {},
        "jobs": [],
        "running": ["helper_1"],
    }
    rows = [
        {"type": "user_message", "content": "go"},
        *([] if word else [{"type": "tool_call", **other}]),
        {"type": f"{kind}_call", **named},
        {"type": "assistant_message", "content": said},
        *([runs, {"type": "assistant_round_start"}] if word else []),
        {"type": f"{kind}_result", **named, "output": "found it"},
        *([] if word else [{"type": "tool_result", **other, "output": "echo"}]),
    ]
    events = [{"event_id": i, **place, **row} for i, row in enumerate(rows, 1)]
    messages = replay_conversation(
        normalize_resumable_events(events), include_metadata=True, as_told=True
    )
    called = [call["id"] for m in messages for call in m.get("tool_calls") or ()]
    answers = [m["tool_call_id"] for m in messages if m["role"] == "tool"]
    assert sorted(called) == sorted(answers)
    if called:
        at = next(i for i, m in enumerate(messages) if m.get("tool_calls"))
        behind = messages[at + 1 : at + 1 + len(called)]
        assert [m["role"] for m in behind] == ["tool"] * len(called)
    [told] = [m for m in messages if "found it" in str(m["content"])]
    if told["role"] == "user":
        assert "helper_1" in told["content"]
