"""The spans of a session: what they are, how long, and whether they failed."""

from contextlib import closing

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.viewer.timeline import build_timeline_payload


def _timeline(tmp_path, events, limit=100, after=None):
    """``events``: (type, data) or (type, data, options of ``append_event``)."""
    with closing(SessionStore(str(tmp_path / "s.kohakutr"))) as store:
        store.init_meta("sess", "agent", "/p", "/w", ["alice"])
        for kind, data, *options in events:
            store.append_event("alice", kind, data, **(options[0] if options else {}))
        store.flush()
        return build_timeline_payload(
            store, "sess", agent=None, limit=limit, after=after
        )


def test_the_spans_of_a_turn_carry_no_content(tmp_path):
    turn = {"turn_index": 1}
    out = _timeline(
        tmp_path,
        [
            ("user_message", {"content": "hi"}, turn),
            ("cache_stats", {"cache_hit_ratio": 0.5}),
            ("tool_call", {"tool": "bash", "duration_ms": 42}, turn),
            ("tool_error", {"error": "boom"}, turn),
            ("subagent_call", {"name": "w"}, {"spawned_in_turn": 3}),
        ],
    )
    said, tool, failed, sub = out["spans"]
    assert [s["type"] for s in (said, failed)] == ["user_message", "tool_error"]
    assert (tool["label"], tool["dur"], tool["turn"]) == ("bash", 42, 1)
    assert [s["err"] for s in out["spans"]] == [False, False, True, False]
    assert sub["turn"] == 3
    assert not any({"content", "output"} & s.keys() for s in out["spans"])


def test_too_many_spans_keep_the_latest(tmp_path):
    out = _timeline(
        tmp_path, [("text_chunk", {"text": str(i)}) for i in range(5)], limit=2
    )
    assert (out["truncated"], [s["eid"] for s in out["spans"]]) == (True, [4, 5])


@pytest.mark.parametrize(
    "result, failed",
    [
        ({"output": "ok"}, False),
        ({"error": "exited with code 1", "exit_code": "1"}, True),
        ({"output": "bad", "exit_code": 2}, True),
    ],
)
def test_a_tool_result_says_whether_it_failed(tmp_path, result, failed):
    out = _timeline(tmp_path, [("tool_result", {"tool": "bash", **result})])
    assert out["spans"][0]["err"] is failed


JOB = {"job_id": "j1", "name": "w", "ts": 100.0}


@pytest.mark.parametrize(
    "events, milliseconds",
    [
        (
            [
                ("tool_call", {"tool": "read", "call_id": "c1", "ts": 100.0}),
                ("tool_result", {"call_id": "c1", "ts": 102.5}),
            ],
            2500,
        ),
        # The duration the sub-agent told counts more than the two times.
        (
            [
                ("subagent_call", JOB),
                ("subagent_result", {"job_id": "j1", "duration": 42.0, "ts": 150.0}),
            ],
            42000,
        ),
        (
            [
                ("subagent_call", {**JOB, "background": True}),
                ("background_result", {"job_id": "j1", "ts": 160.0}),
            ],
            60000,
        ),
        (
            [
                ("processing_start", {"ts": 300.0}, {"turn_index": 1}),
                ("processing_end", {"ts": 305.0}, {"turn_index": 1}),
            ],
            5000,
        ),
        ([("tool_wait", {"tool": "bash", "wait_ms": 84.25})], 84.25),
    ],
    ids=["tool", "subagent", "background", "turn", "wait"],
)
def test_how_long_it_took(tmp_path, events, milliseconds):
    whole = _timeline(tmp_path, events)
    assert whole["spans"][0]["dur"] == milliseconds
    # Who has the first event is told how long it took, once that is known.
    (tmp_path / "later").mkdir()
    news = _timeline(tmp_path / "later", events, after=1)
    told = [(span["eid"], span["dur"]) for span in news["spans"]]
    assert told == [(1, milliseconds), (2, None)][: 2 * (len(events) - 1)]
    assert news["total"] == len(events)


def test_what_a_new_branch_repeats_has_no_span(tmp_path):
    call = {"name": "bash", "call_id": "one"}
    events = [
        (kind, {**call, **carried}, {"turn_index": 1})
        for carried in ({}, {"carried": True})
        for kind in ("tool_call", "tool_result")
    ]
    spans = _timeline(tmp_path, events)["spans"]
    assert [span["type"] for span in spans] == ["tool_call", "tool_result"]
