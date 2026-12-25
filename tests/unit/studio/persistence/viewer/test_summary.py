"""The sums of a session: each token, call and failure counted once."""

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.viewer.summary import (
    build_summary_payload,
)


def _store(tmp_path, name="s.kohakutr") -> SessionStore:
    return SessionStore(str(tmp_path / name))


@pytest.fixture
def overview_store(tmp_path):
    store = _store(tmp_path)
    store.init_meta("synthetic", "terrarium", "", "", ["alice", "empty"])
    store.meta["viewer_default_agent"] = "bob"
    store.meta["forked_children"] = ["child"]
    for _ in range(2):
        store.append_event("alice", "tool_call", {"name": "read"}, turn_index=1)
    for _ in range(2):
        store.append_event(
            "alice",
            "token_usage",
            {"prompt_tokens": 100, "completion_tokens": 20},
            turn_index=1,
        )
    store.append_event(
        "alice",
        "turn_token_usage",
        {"prompt_tokens": 10, "completion_tokens": 3, "cached_tokens": 2},
        turn_index=1,
    )
    store.append_event(
        "alice", "token_usage", {"prompt_tokens": 7, "completion_tokens": 2}
    )
    store.append_event(
        "alice",
        "subagent_token_usage",
        {
            "job_id": "job1",
            "name": "explore",
            "prompt_tokens": 5,
            "completion_tokens": 1,
            "cost_usd": 0.1,
        },
        turn_index=1,
    )
    store.append_event(
        "alice",
        "subagent_token_usage",
        {
            "job_id": "job1",
            "name": "explore",
            "prompt_tokens": 8,
            "completion_tokens": 2,
        },
        turn_index=2,
    )
    store.append_event(
        "alice",
        "subagent_result",
        {
            "job_id": "job1",
            "name": "explore",
            "prompt_tokens": 9,
            "completion_tokens": 3,
            "cost_usd": 0.2,
            "success": True,
        },
        turn_index=2,
    )
    store.append_event(
        "alice",
        "subagent_result",
        {"prompt_tokens": 2, "completion_tokens": 1, "success": False},
        turn_index=3,
    )
    store.append_event("alice", "compact_complete", {}, turn_index=2)
    store.append_event("alice", "tool_result", {"exit_code": 1}, turn_index=1)
    store.save_turn_rollup(
        "alice",
        1,
        {
            "tokens_in": 50,
            "tokens_out": 6,
            "tokens_cached": 4,
            "cost_usd": 0.4,
            "tool_calls": 0,
        },
    )
    store.save_turn_rollup(
        "alice", 4, {"tokens_in": 2, "tokens_out": 1, "cost_usd": None}
    )
    store.append_event(
        "bob",
        "turn_token_usage",
        {"prompt_tokens": 4, "completion_tokens": 1},
        turn_index=1,
    )
    store.append_event(
        "alice:attached:review:0",
        "token_usage",
        {"prompt_tokens": 3, "completion_tokens": 2},
        turn_index=1,
    )
    store.flush()
    try:
        yield store
    finally:
        store.close(update_status=False)


NO_MEDIA = {"pictures": 0, "videos": 0, "covered_media": 0, "unpriced_media": 0}


class TestCompleteSummary:
    @pytest.mark.parametrize("agent", [None, "alice"])
    def test_complete_summary_contract(self, overview_store, agent):
        store = overview_store
        meta = store.load_meta()
        graph = agent is None
        expected = {
            key: meta.get(key)
            for key in (
                "format_version",
                "status",
                "created_at",
                "last_active",
                "config_type",
                "config_path",
            )
        }
        expected.update(
            session_name="sample",
            session_id="synthetic",
            lineage={},
            agents=(
                ["bob", "alice", "empty", "alice:attached:review:0"]
                if graph
                else ["alice"]
            ),
            totals={
                "turns": 6 if graph else 4,
                "tokens": {
                    "prompt": 35 if graph else 63,
                    "completion": 12 if graph else 11,
                    "cached": 2 if graph else 4,
                },
                "cost_usd": 0.6000000000000001,
                **NO_MEDIA,
                "covered_usd": 0,
                "covered_tokens": 0,
                "unpriced_tokens": 22 if graph else 6,
                "tool_calls": 2,
                "errors": 2,
                "compacts": 1,
                "forks": 1,
                "attached_agents": 1,
            },
            error_turns=[1, 3],
            compact_turns=[2],
            hot_turns=[
                {
                    "agent": agent,
                    "turn_index": turn,
                    "cost_usd": cost,
                    "tokens_in": tin,
                    "tokens_out": tout,
                    **NO_MEDIA,
                    "covered_usd": 0,
                    "covered_tokens": 0,
                    "unpriced_tokens": unknown,
                }
                for turn, cost, tin, tout, unknown in [
                    # What the saved row of the turn names is known; bob's part is not.
                    (
                        1,
                        0.4,
                        57 if graph else 50,
                        9 if graph else 6,
                        10 if graph else 0,
                    ),
                    (2, 0.2, 9, 3, 0),
                    # Turns without a known cost come after the priced ones.
                    (3, None, 2, 1, 3),
                    (4, None, 2, 1, 3),
                ]
            ],
        )
        if graph:
            # The last report of job1, and the one without a job.
            expected["totals"]["subagents"] = {
                "tokens": {"prompt": 11, "completion": 4, "cached": 0},
                "cost_usd": 0.2,
                "covered_usd": 0,
                "covered_tokens": 0,
                "unpriced_tokens": 3,
                **NO_MEDIA,
            }
            expected["totals"]["side_conversations"] = {
                "tokens": {"prompt": 0, "completion": 0, "cached": 0},
                "cost_usd": None,
                "covered_usd": 0,
                "covered_tokens": 0,
                "unpriced_tokens": 0,
                **NO_MEDIA,
            }
        assert build_summary_payload(store, "sample", agent) == expected

    @pytest.mark.parametrize("name", ["", 7, [], {}])
    def test_diagnostic_only_metadata_namespace(self, tmp_path, name):
        store = _store(tmp_path)
        try:
            store.init_meta("odd", "agent", "", "", [name])
            store.append_event(str(name), "tool_call", {"name": "read"}, turn_index=1)
            store.append_event(str(name), "tool_result", {"exit_code": 1}, turn_index=1)
            result = build_summary_payload(store, "sample", None)
            assert result["agents"][0] == name
            assert result["totals"]["tool_calls"] == len(result["agents"])
            assert result["error_turns"] == [1]
        finally:
            store.close()
