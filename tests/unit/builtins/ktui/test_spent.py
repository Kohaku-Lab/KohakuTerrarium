"""The money of a conversation in ktui: counted once, and said in words."""

import pytest

from kohakuterrarium.llm.cost import no_cost
from kohakuterrarium.terminal.ktui.history.spent import Usage, money, money_in_short


def cost(**fields):
    return {**no_cost(), **fields}


@pytest.mark.parametrize(
    ("spent", "said", "short"),
    [
        (cost(), "$0.0000", "$0.00"),
        (cost(cost_usd=0.5), "$0.5000", "$0.50"),
        (cost(unpriced_tokens=1500), "price unknown for 1.5k tokens", "price unknown"),
        (
            cost(cost_usd=2, covered_usd=2, covered_tokens=9),
            "part of your subscription ($2.0000 if paid by API)",
            "subscription",
        ),
        (cost(covered_tokens=9), "part of your subscription", "subscription"),
        (
            cost(cost_usd=0.5, covered_tokens=9),
            "$0.5000 · subscription: used too, API price unknown",
            "$0.50 · subscription",
        ),
        (
            cost(cost_usd=2.5, covered_usd=2, covered_tokens=9, unpriced_tokens=7),
            "$0.5000 · subscription: $2.0000 if paid by API"
            " · price unknown for 7 tokens",
            "$0.50 · subscription · unknown",
        ),
        (
            cost(covered_media=2, unpriced_media=2, pictures=2),
            "part of your subscription · price unknown for 2 pictures and videos",
            "subscription · unknown",
        ),
    ],
)
def test_money_says_who_pays_and_what_is_not_known(spent, said, short):
    assert money(spent) == said
    assert money_in_short(spent) == short


def test_a_request_brings_its_cost_or_is_estimated_by_the_model():
    usage = Usage(model="claude/claude-opus-5-6")
    usage.add({"prompt_tokens": 1_000_000, "cost_usd": 9.0})
    assert usage.cost["cost_usd"] == 9
    usage.add({"completion_tokens": 1_000_000})
    assert usage.cost["cost_usd"] == 9 + 20
    assert usage.last_prompt == 1_000_000


def test_totals_of_a_server_replace_what_was_counted():
    usage = Usage(model="codex/gpt-6-sol")
    usage.add({"prompt_tokens": 5, "cost_usd": 3.0})
    usage.start_from({"prompt": 10, "completion": 2, "cost_usd": 0.5})
    assert (usage.tokens_in, usage.cost["cost_usd"]) == (10, 0.5)
    # A server that sends only tokens: the price of its model, paid by the subscription.
    usage.start_from({"prompt": 1_000_000})
    assert usage.cost["covered_usd"] == usage.cost["cost_usd"] == 2


def test_a_sub_agent_counts_with_its_largest_report():
    usage = Usage(model="claude-opus-5-6")
    usage.add({"prompt_tokens": 1, "cost_usd": 1.0})
    for total, dollars in ((100, 0.1), (300, 0.3), (200, 0.2)):
        report = {"job_id": "a", "total_tokens": total, "cost_usd": dollars}
        usage.report(report)
    usage.report({"job_id": "b", "total_tokens": 5, "unpriced_tokens": 5})
    usage.report({"job_id": "", "total_tokens": 5, "cost_usd": 4.0})
    usage.report({"job_id": "c", "total_tokens": 0, "pictures": 1, "cost_usd": 0.5})
    assert usage.child_cost() == cost(cost_usd=0.8, unpriced_tokens=5, pictures=1)
    assert usage.whole_cost()["cost_usd"] == pytest.approx(1.8)


def test_a_conversation_kept_short_is_measured_against_that_length():
    usage = Usage(last_prompt=40_000)
    assert usage.context_words() == ""
    usage.take_sizes({"max_context": 1_000_000})
    assert (usage.context_pct(), usage.context_words()) == (4, "4% of 1.0M")
    usage.take_sizes({"max_context": 1_000_000, "context_limit": 50_000})
    assert usage.context_pct() == 80
    assert usage.context_words() == "80% of 50.0k (the model holds 1.0M)"
    usage.take_sizes({"model": "other"})
    assert usage.context_pct() == 80
