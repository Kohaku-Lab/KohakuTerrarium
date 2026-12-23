"""``studio/usage/plans.py``: what is left of a subscription, where KT can ask."""

import asyncio

from kohakuterrarium.studio.usage import plans

CODEX = {
    "status": "ok",
    "snapshots": [
        {
            "limit_name": None,
            "primary": {"used_percent": 40, "window_minutes": 300, "resets_at": 9},
            "secondary": {"used_percent": 5, "window_minutes": 10080},
        },
        {"limit_name": "spark", "primary": None, "secondary": None},
    ],
}


def _answers(monkeypatch, codex, grok):
    async def give(answer):
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(plans, "get_usage_async", lambda: give(codex))
    monkeypatch.setattr(plans, "get_usage", lambda: give(grok))


async def test_only_what_is_signed_in(monkeypatch):
    _answers(monkeypatch, CODEX, {"status": "not_logged_in"})
    (codex,) = await plans.plans_left()
    assert [(w.name, w.used_percent, w.resets_at) for w in codex.windows] == [
        ("5 hours", 40, 9),
        ("7 days", 5, None),
    ]


async def test_a_provider_that_does_not_answer_is_still_named(monkeypatch):
    _answers(monkeypatch, RuntimeError("401"), {"status": "auth_expired"})
    assert await plans.plans_left() == [
        plans.Plan("codex"),
        plans.Plan("grok-subscription"),
    ]
    monkeypatch.setattr(plans, "SECONDS", 0.01)
    monkeypatch.setattr(plans, "get_usage_async", lambda: asyncio.sleep(60))
    assert (await plans.plans_left())[0] == plans.Plan("codex")
