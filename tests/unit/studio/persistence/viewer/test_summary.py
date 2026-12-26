"""The sums of a session: each token, call and failure counted once."""

from contextlib import closing

import pytest

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.viewer.summary import build_summary_payload


@pytest.fixture
def store(tmp_path):
    """Alice with every kind of record that tells of use, bob, and one attached."""
    with closing(SessionStore(str(tmp_path / "s.kohakutr"))) as store:
        store.init_meta("synthetic", "terrarium", "", "", ["alice", "empty"])
        store.meta["viewer_default_agent"] = "bob"

        def add(kind, turn=None, tokens=(), agent="alice", **more):
            used = dict(zip(("prompt_tokens", "completion_tokens"), tokens))
            at = {"turn_index": turn} if turn else {}
            store.append_event(agent, kind, used | more, **at)

        for _ in range(2):
            add("tool_call", 1, name="read")
            add("token_usage", 1, (100, 20))
        # The sum of a turn counts in place of its calls.
        add("turn_token_usage", 1, (10, 3), cached_tokens=2)
        add("token_usage", None, (7, 2))
        # One job tells three times what it has used so far.
        job = {"job_id": "job1", "name": "explore"}
        add("subagent_token_usage", 1, (5, 1), cost_usd=0.1, **job)
        add("subagent_token_usage", 2, (8, 2), **job)
        add("subagent_result", 2, (9, 3), cost_usd=0.2, success=True, **job)
        add("subagent_result", 3, (2, 1), success=False)
        add("compact_complete", 2)
        add("tool_result", 1, exit_code=1)
        # What was saved of a turn counts more than its events.
        saved = {"tokens_in": 50, "tokens_out": 6, "tokens_cached": 4, "cost_usd": 0.4}
        store.save_turn_rollup("alice", 1, saved)
        late = {"tokens_in": 2, "tokens_out": 1, "cost_usd": None}
        store.save_turn_rollup("alice", 4, late)
        add("turn_token_usage", 1, (4, 1), "bob")
        add("token_usage", 1, (3, 2), "alice:attached:review:0")
        store.flush()
        yield store


@pytest.mark.parametrize(
    "agent, agents, turns, tokens, unpriced, first_turn",
    [
        (
            None,
            ["bob", "alice", "empty", "alice:attached:review:0"],
            6,
            {"prompt": 35, "completion": 12, "cached": 2},
            22,
            (1, 0.4, 57, 9, 10),
        ),
        (
            "alice",
            ["alice"],
            4,
            {"prompt": 63, "completion": 11, "cached": 4},
            6,
            (1, 0.4, 50, 6, 0),
        ),
    ],
)
def test_the_sums(store, agent, agents, turns, tokens, unpriced, first_turn):
    told = build_summary_payload(store, "sample", agent)
    totals = told["totals"]
    assert (told["agents"], totals["turns"], totals["tokens"]) == (
        agents,
        turns,
        tokens,
    )
    assert totals["cost_usd"] == pytest.approx(0.6)
    assert totals["unpriced_tokens"] == unpriced
    counted = [totals[one] for one in ("tool_calls", "errors", "compacts")]
    assert counted == [2, 2, 1]
    assert (told["error_turns"], told["compact_turns"]) == ([1, 3], [2])
    # Turns without a known cost come after the priced ones.
    shown = "turn_index cost_usd tokens_in tokens_out unpriced_tokens".split()
    hot = [tuple(turn[one] for one in shown) for turn in told["hot_turns"]]
    assert hot == [
        first_turn,
        (2, 0.2, 9, 3, 0),
        (3, None, 2, 1, 3),
        (4, None, 2, 1, 3),
    ]


def test_what_the_sub_agents_used_is_told_apart(store):
    children = build_summary_payload(store, "sample", None)["totals"]["subagents"]
    # The last report of job1, and the one without a job.
    assert children["tokens"] == {"prompt": 11, "completion": 4, "cached": 0}
    assert (children["cost_usd"], children["unpriced_tokens"]) == (0.2, 3)


def test_the_sums_of_nobody_are_not_those_of_a_creature_without_work(store):
    with pytest.raises(NotFoundError):
        build_summary_payload(store, "sample", "nobody")
