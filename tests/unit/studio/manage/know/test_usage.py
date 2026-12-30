"""``kt_look`` at 'usage': one call answers what KT costs."""

from datetime import datetime

import pytest

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.llm.cost import no_cost
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.identity.ui_prefs import save_prefs
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.know import usage as page
from kohakuterrarium.studio.manage.know.look import know
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.studio.usage.plans import Plan, Window
from kohakuterrarium.studio.usage.report import money

MILLION = 1_000_000
NOON = datetime(2026, 12, 30, 12, 5).timestamp()


@pytest.fixture
def reach(tmp_path, monkeypatch):
    async def signed_in():
        told = Window("Opus", 30, minutes=10080, measured_at=NOON)
        return [Plan("codex", (Window("", 40, minutes=300),)), Plan("cc", (told,))]

    monkeypatch.setattr(page, "plans_left", signed_in)
    save_prefs({"kt-locale": "en"})
    yield Reach(session_dir=tmp_path)
    close_session_index()


def _session(folder, name, creature, model, tokens):
    store = SessionStore(folder / f"{name}.kohakutr")
    store.init_meta(name, "agent", "/p", "/w", [creature])
    now = datetime.now().timestamp()
    store.append_event(creature, "session_info", {"model": model, "llm_name": model})
    event = {"ts": now, "prompt_tokens": tokens, "cached_tokens": tokens // 2}
    store.append_event(creature, "turn_token_usage", event, turn_index=1)
    store.close()


@pytest.mark.parametrize(
    ("cost", "said"),
    [
        ({}, "$0.00"),
        ({"cost_usd": 1.5}, "$1.50"),
        ({"cost_usd": 0.001}, "less than $0.01"),
        (
            {"cost_usd": 2, "covered_usd": 2, "covered_tokens": 9},
            "covered by a subscription ($2.00 if paid by API)",
        ),
        (
            {"cost_usd": 0.001, "covered_usd": 0.001, "covered_tokens": 9},
            "covered by a subscription",
        ),
        ({"unpriced_tokens": 1500}, "no price known for 1.5k tokens"),
        (
            {
                "cost_usd": 3,
                "covered_usd": 2,
                "covered_tokens": 9,
                "unpriced_tokens": 7,
            },
            "$1.00 + covered by a subscription ($2.00 if paid by API)"
            " + no price known for 7 tokens",
        ),
    ],
)
def test_money_says_who_pays_and_what_is_not_known(cost, said):
    assert money({**no_cost(), **cost}) == said


async def test_everything_a_question_about_cost_needs(reach, tmp_path):
    _session(tmp_path, "fix", "ann", "openai/gpt-6-sol", MILLION)
    _session(tmp_path, "trip", "bob", "codex/gpt-6-sol", 2 * MILLION)
    _session(tmp_path, "poem", "bob", "mystery/zebra", 1000)
    text = await know(None, reach, "usage", "", "")
    lines = text.splitlines()
    today = next(line for line in lines if line.startswith("Today: "))
    assert today.startswith("Today: 3.0M in (1.5M of it cached), 0 out: $")
    assert "if paid by API)" in today and "no price known for 1.0k tokens" in today
    assert sum(line.startswith("- bob: 2.0M in") for line in lines) == 1
    assert any(line.startswith("- openai/gpt-6-sol: 1.0M in") for line in lines)
    assert any(line.startswith("- trip: 2.0M in") for line in lines)
    assert "- codex: 5 hours: 60% left" in lines
    # A figure that came with an answer says how old it is.
    assert "- cc: Opus 7 days: 70% left (as of Wed 30 Dec 12:05)" in lines
    assert "| What is left of a Codex, Grok or Claude Code subscription |" in text
    assert "(/?open=guide/cost)" in text
    month = await know(None, reach, "usage", "30", "")
    assert "Last 30 days: 3.0M in" in month and "By day" not in month
    for wrong in ("0", "zebra", "9999"):
        with pytest.raises(NotFoundError, match="usage/30"):
            await know(None, reach, "usage", wrong, "")


async def test_a_question_in_the_guide_brings_the_sum_along(reach, tmp_path):
    _session(tmp_path, "fix", "ann", "openai/gpt-6-sol", MILLION)
    for language, name, search in (
        ("en", "cost", ""),
        ("en", "", "what does it cost"),
        ("zh-TW", "", "費用"),
    ):
        save_prefs({"kt-locale": language})
        text = await know(None, reach, "guide", name, search)
        now = text.partition("## In this KT now")[2]
        assert "today 1.0M in" in now and "at='usage'" in now


async def test_nothing_used_and_a_plan_kt_cannot_ask(reach, tmp_path, monkeypatch):
    async def none():
        return []

    monkeypatch.setattr(page, "plans_left", none)
    empty = await know(None, reach, "usage", "", "")
    assert "Today: nothing" in empty and "By model" not in empty
    assert "What is left of subscriptions:" not in empty
    _session(tmp_path, "code", "ann", "codex/gpt-6-sol", 10)
    text = await know(None, reach, "usage", "", "")
    assert "- codex: KT cannot see what is left" in text
