"""Tokens of a plugin's own requests in the totals of a session."""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.modules.plugin.usage import record_usage
from kohakuterrarium.session.output.output import SessionOutput
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.token_views import token_usage
from kohakuterrarium.testing.output import OutputRecorder


async def test_usage_adds_up_under_its_role_and_not_as_the_agents_own(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    agent = SimpleNamespace(
        config=SimpleNamespace(name="alice"), _turn_index=2, _branch_id=1
    )
    router = agent.output_router = OutputRouter(OutputRecorder())
    output = SessionOutput("alice", store, agent)
    router.add_secondary(output)
    try:
        router.notify_activity(
            "token_usage", "", metadata={"prompt_tokens": 50, "completion_tokens": 5}
        )
        record_usage(agent, "memory", {"prompt_tokens": 100, "completion_tokens": 10})
        # A smaller request later is no older state of the first one.
        record_usage(
            agent,
            "memory",
            {"prompt_tokens": 20, "completion_tokens": 1, "cached_tokens": 8},
        )
        opus = SimpleNamespace(provider_name="anthropic", model="claude-opus-5-6")
        record_usage(agent, "judge", {"prompt_tokens": 7, "completion_tokens": 0}, opus)
        record_usage(agent, "judge", {})
        await asyncio.sleep(0)
        await output.drain()

        totals = token_usage(store, "alice", include_subagents=True, by_turn=True)
        rows = [
            e for e in store.get_events("alice") if e["type"] == "subagent_token_usage"
        ]
    finally:
        store.close()

    assert (totals["prompt_tokens"], totals["completion_tokens"]) == (50, 5)
    assert [(r["name"], r["total_tokens"], r["cached_tokens"]) for r in rows] == [
        ("memory", 110, 0),
        ("memory", 21, 8),
        ("judge", 7, 0),
    ]
    assert [r["unpriced_tokens"] for r in rows] == [110, 21, 0]
    assert rows[2]["cost_usd"] == pytest.approx(7 * 4 / 1e6)
    assert len({r["job_id"] for r in rows}) == 3
    assert sum(turn["prompt"] for turn in totals["by_turn"]) == 50 + 100 + 20 + 7


def test_nothing_happens_without_an_agent():
    record_usage(None, "memory", {"prompt_tokens": 1})
