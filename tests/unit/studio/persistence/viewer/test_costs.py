"""The cost of recorded token events: their own, or an estimate for that day."""

from datetime import datetime, timezone

import pytest

from kohakuterrarium.api.routes.persistence.viewer.cluster_merge import merge_summary
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.viewer.costs import with_costs
from kohakuterrarium.studio.persistence.viewer.rollups import rollups_or_derived
from kohakuterrarium.studio.persistence.viewer.summary import (
    build_subagent_usage,
    build_summary_payload,
)

MILLION = {"prompt_tokens": 1_000_000}


def used(kind="token_usage", **fields):
    return {"type": kind, **MILLION, **fields}


def info(model, llm_name=""):
    return {"type": "session_info", "model": model, "llm_name": llm_name}


def dollars(events):
    return [e["cost_usd"] for e in with_costs(events) if "cost_usd" in e]


def test_a_recorded_cost_stays_as_it_is():
    event = used(cost_usd=0.25, covered_usd=0.0)
    assert with_costs([info("claude-opus-5-6"), event])[1] == event


def test_tokens_count_as_those_of_the_model_used_at_that_point():
    events = [
        used(),  # before the first note of a model
        info("claude-opus-5-6"),
        used("turn_token_usage"),
        info("claude-sonnet-5-6"),
        info(""),  # says nothing about a model
        used(),
    ]
    assert dollars(events) == [4, 4, 2]


def test_the_selector_says_whether_a_subscription_pays():
    own, codex = (
        with_costs([info("gpt-6-sol", name), used()])[1]
        for name in ("openai/gpt-6-sol", "codex/gpt-6-sol@reasoning=high")
    )
    assert (own["covered_usd"], codex["covered_usd"]) == (0, 2)


def test_a_sub_agent_has_a_model_of_its_own():
    call = {"type": "subagent_call", "job_id": "j", "model": "claude-haiku-5-5"}
    events = [
        info("claude-opus-5-6"),
        call,
        used("subagent_result", job_id="j"),
        used("subagent_result", job_id="other"),
    ]
    known, unknown = with_costs(events)[2:]
    assert known["cost_usd"] == 0.1
    assert (unknown["cost_usd"], unknown["unpriced_tokens"]) == (0, 1_000_000)


def test_the_price_is_that_of_the_day():
    days = [datetime(y, 2, 1, tzinfo=timezone.utc).timestamp() for y in (2026, 2027)]
    events = [info("gemini-3.8-flash"), *(used(ts=ts) for ts in days), used(ts="no")]
    assert dollars(events)[:2] == [0.75, 1.5]


def test_a_saved_session_shows_what_is_paid_covered_and_unknown(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    try:
        store.init_meta("s", "agent", "/p", "/w", ["ann"])

        def add(kind, turn, **data):
            store.append_event("ann", kind, data, turn_index=turn)

        add("session_info", 1, model="gpt-6-sol", llm_name="codex/gpt-6-sol")
        add("turn_token_usage", 1, **MILLION)
        add("turn_token_usage", 2, prompt_tokens=10, cost_usd=0.5)
        add("subagent_result", 2, name="look", job_id="j", prompt_tokens=30)
        add("subagent_call", 2, name="see", job_id="k", model="claude-haiku-5-5")
        add("subagent_result", 2, name="see", job_id="k", **MILLION)
        add("subagent_token_usage", 2, name="btw", job_id="f:1", prompt_tokens=5)
        store.flush()
        totals = build_summary_payload(store, "s", None)["totals"]
        alone = build_subagent_usage(store, "s")["totals"]
        turns = rollups_or_derived(store, "ann")
    finally:
        store.close()
    assert totals["cost_usd"] == pytest.approx(2.6)
    assert totals["covered_usd"] == 2
    assert (totals["covered_tokens"], totals["unpriced_tokens"]) == (1_000_000, 35)
    children, asked = totals["subagents"], totals["side_conversations"]
    assert alone == {"subagents": children, "side_conversations": asked}
    assert children["tokens"] == {"prompt": 1_000_035, "completion": 0, "cached": 0}
    assert (children["cost_usd"], children["unpriced_tokens"]) == (0.1, 35)
    assert (asked["tokens"]["prompt"], asked["unpriced_tokens"]) == (5, 5)
    both = merge_summary([("a", {"totals": totals}), ("b", {"totals": totals})], "s")
    assert both["totals"]["covered_usd"] == 4
    assert both["totals"]["subagents"]["tokens"]["prompt"] == 2_000_070
    assert both["totals"]["subagents"]["unpriced_tokens"] == 70
    assert both["totals"]["side_conversations"]["tokens"]["prompt"] == 10
    first, second = sorted(turns, key=lambda t: t["turn_index"])
    assert (first["cost_usd"], first["covered_usd"]) == (2, 2)
    assert (second["cost_usd"], second["covered_usd"]) == (0.6, 0)


def test_a_creature_that_is_on_another_machine_has_not_left():
    here = {"present": ["ann"], "left": [{"name": "bob"}, {"name": "eve"}]}
    there = {"present": ["bob"], "left": []}
    both = merge_summary([("a", here), ("b", there)], "s")
    assert [one["name"] for one in both["left"]] == ["eve"]
