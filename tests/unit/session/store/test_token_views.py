"""What a session says of the tokens its agents and their sub-agents used."""

import pytest


def _counts(usage):
    return tuple(
        usage[f"{key}_tokens"] for key in ("prompt", "completion", "cached", "total")
    )


def _subagents(store):
    """Prompt and completion of every run of alice."""
    runs = store.token_usage("alice", include_subagents=True)["subagents"]
    return {
        path.removeprefix("alice:subagent:"): _counts(usage)[:2]
        for path, usage in runs.items()
    }


@pytest.mark.parametrize(
    ("saved", "counts"),
    [
        (None, (0, 0, 0, 0)),
        (["junk"], (0, 0, 0, 0)),
        (
            {
                "total_input_tokens": 10,
                "total_output_tokens": 7,
                "total_cached_tokens": 3,
            },
            (10, 7, 3, 17),
        ),
        (
            {"prompt_tokens": 5, "completion_tokens": "4", "cached_tokens": 1},
            (5, 4, 1, 9),
        ),
        ({"tokens_in": 2, "tokens_out": 3, "tokens_cached": 1}, (2, 3, 1, 5)),
        ({"prompt_tokens": 1, "total_tokens": 99}, (1, 0, 0, 99)),
        ({"prompt_tokens": 4, "completion_tokens": 5, "total_tokens": 0}, (4, 5, 0, 9)),
        ({"prompt_tokens": 4, "total_tokens": ["no", "number"]}, (4, 0, 0, 4)),
        ({"prompt_tokens": "no number", "completion_tokens": None}, (0, 0, 0, 0)),
    ],
    ids=[
        "nothing",
        "no-dict",
        "totals",
        "prompt-completion",
        "in-out",
        "own-total",
        "zero-total",
        "bad-total",
        "bad-counts",
    ],
)
def test_usage_of_an_agent(store, saved, counts):
    if saved is not None:
        store.state["alice:token_usage"] = saved
    usage = store.token_usage("alice", include_subagents=True, include_attached=True)
    assert usage["agent"] == "alice"
    assert _counts(usage) == counts
    assert usage["subagents"] == usage["attached"] == {}


_FAILED = {"type": "subagent_result", "name": "explore", "error": "x", "job_id": "j1"}


def _update(prompt):
    return {
        "type": "subagent_token_usage",
        "name": "explore",
        "job_id": "j1",
        "prompt_tokens": prompt,
    }


@pytest.mark.parametrize(
    ("events", "runs"),
    [
        ([{"name": "plan", "job_id": "j", "prompt_tokens": 5}], {"plan:0": (5, 0)}),
        ([{"subagent": "plan", "prompt_tokens": 5}], {"plan:0": (5, 0)}),
        ([{"subagent_name": "plan", "prompt_tokens": 5}], {"plan:0": (5, 0)}),
        ([{"job_id": "agent_plan_3", "prompt_tokens": 5}], {"plan:0": (5, 0)}),
        ([{"name": "", "job_id": "j1", "prompt_tokens": 5}], {}),
        ([{"name": "explore", "success": True, "prompt_tokens": 0}], {}),
        (
            [{**_FAILED, "prompt_tokens": 5}, {**_FAILED, "carried": True}],
            {"explore:0": (5, 0)},
        ),
        (
            [
                _update(9),
                {"name": "explore", "job_id": "j1", "completion_tokens": 2},
            ],
            {"explore:0": (9, 2)},
        ),
        ([_update(50), _update(10)], {"explore:0": (50, 0)}),
    ],
    ids=[
        "name",
        "subagent",
        "subagent-name",
        "name-in-job",
        "no-name",
        "successful-without-tokens",
        "failed-and-repeated-by-a-branch",
        "result-completes-update",
        "lower-update",
    ],
)
def test_runs_known_by_their_events_only(store, events, runs):
    for event in events:
        store.append_event("alice", event.get("type", "subagent_result"), dict(event))
    assert _subagents(store) == runs


def test_runs_take_their_events_in_order(store):
    for run in (0, 0, 1, 2):
        store.save_subagent("alice", "explore", run, {"task": "t"})
    for malformed in ("explore:notanint:meta", "explore:0:state", "onlytwo:meta"):
        store.subagents[f"alice:{malformed}"] = {"x": 1}
    for job, tokens in (("j1", 5), ("j2", 6)):
        store.append_event(
            "alice",
            "subagent_result",
            {"name": "explore", "job_id": job, "prompt_tokens": tokens},
        )
    assert _subagents(store) == {
        "explore:0": (5, 0),
        "explore:1": (6, 0),
        "explore:2": (0, 0),
    }


def test_the_usage_of_each_turn_is_counted_from_events(store):
    """Later numbers of one job replace earlier ones; other jobs are added."""
    store.append_event("alice", "user_message", {"content": "hi"}, turn_index=1)
    for turn, kind, job, prompt, completion in (
        (1, "token_usage", None, 10, 5),
        (1, "subagent_token_usage", "j1", 30, 10),
        (1, "subagent_token_usage", "j1", 60, 20),
        (1, "subagent_result", "j1", 60, 20),
        (1, "subagent_result", "j2", 40, 0),
        (3, "token_usage", None, 2, 1),
    ):
        data = {"prompt_tokens": prompt, "completion_tokens": completion}
        if job:
            data |= {"job_id": job, "name": "explore"}
        store.append_event("alice", kind, data, turn_index=turn)
    store.append_event("alice", "text", {"content": "hi"}, turn_index=4)
    assert store.token_usage("alice", by_turn=True)["by_turn"] == [
        {"turn_index": 1, "prompt": 110, "completion": 25, "cached": 0},
        {"turn_index": 3, "prompt": 2, "completion": 1, "cached": 0},
    ]
    row = {"tokens_in": 5, "tokens_out": 6, "tokens_cached": 1}
    store.save_turn_rollup("alice", 1, row)
    assert store.token_usage("alice", by_turn=True)["by_turn"] == [
        {"turn_index": 1, "prompt": 5, "completion": 6, "cached": 1}
    ]


def test_all_loops_of_a_session(store):
    """The agents of the metadata, those only events know, then the attached ones."""
    assert store.token_usage_all_loops() == []
    store.init_meta("sess", "agent", "/p", "/w", ["alice"])
    usage = {"carol": 4, "alice": 7, "alice:attached:rev:0": 3}
    for name, tokens in usage.items():
        store.append_event(name, "x", {})
        store.save_state(name, token_usage={"prompt_tokens": tokens})
    store.save_subagent("carol", "explore", 0, {"task": "t"})
    store.append_event(
        "carol",
        "subagent_result",
        {"name": "explore", "job_id": "j1", "prompt_tokens": 2},
    )
    loops = store.token_usage_all_loops()
    assert [(name, usage["prompt_tokens"]) for name, usage in loops] == [
        ("alice", 7),
        ("carol", 4),
        ("carol:subagent:explore:0", 2),
        ("alice:attached:rev:0", 3),
    ]
