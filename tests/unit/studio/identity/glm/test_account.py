"""``studio/identity/glm/account.py``: what the answers of Zhipu and Z.ai say."""

import json
import time
from datetime import datetime, timezone

import httpx
import pytest

from kohakuterrarium.studio.identity.glm.account import (
    GlmRefusedError,
    ResetCard,
    fetch_windows,
    list_cards,
    root_of,
    use_card,
)
from tests.helpers.logins.fake_glm import card, refuses, said

ROOT = "https://open.bigmodel.cn"
HOUR = {"type": "TOKENS_LIMIT", "unit": 3, "number": 5, "percentage": 12}


def _answers(*bodies, asked=None):
    """The service, which gives one body (or status) after the other."""
    left = list(bodies)

    def answer(request: httpx.Request) -> httpx.Response:
        if asked is not None:
            asked.append(request)
        body = left.pop(0)
        if isinstance(body, Exception):
            raise body
        if isinstance(body, int):
            return httpx.Response(body, text="<html>")
        return httpx.Response(200, json=body)

    return httpx.MockTransport(answer)


@pytest.mark.parametrize(
    ("address", "root"),
    [
        ("https://open.bigmodel.cn/api/anthropic", ROOT),
        ("https://open.bigmodel.cn/api/coding/paas/v4/", ROOT),
        ("https://api.z.ai/api/anthropic/", "https://api.z.ai"),
        # Keys that are paid by use, and addresses that must not get the key.
        ("https://open.bigmodel.cn/api/paas/v4", ""),
        ("https://open.bigmodel.cn/api/anthropic-other", ""),
        ("https://open.bigmodel.cn.evil.test/api/anthropic", ""),
        ("http://open.bigmodel.cn/api/anthropic", ""),
        ("https://relay.test/api/anthropic", ""),
        ("", ""),
    ],
)
def test_only_an_address_of_the_plan_is_asked(address, root):
    assert root_of(address) == root


@pytest.mark.parametrize(
    ("limit", "expected"),
    [
        (HOUR, (12, 300)),
        ({**HOUR, "number": 0}, (12, 300)),
        ({**HOUR, "type": "CREDIT_LIMIT", "unit": 6, "number": 7}, (12, 10080)),
        ({"unit": 6, "usage": 10000, "currentValue": 2500}, (25, 10080)),
        ({**HOUR, "unit": 99}, (12, None)),
        ({**HOUR, "type": "TIME_LIMIT"}, None),
        ({**HOUR, "usage": 0, "percentage": 100}, None),
        ({"unit": 3}, None),
        ("no limit", None),
    ],
)
async def test_what_a_limit_says(limit, expected):
    service = _answers(said({"limits": [limit]}), said({}))
    windows, _ = await fetch_windows(ROOT, "key", transport=service)
    assert [(one.used_percent, one.minutes) for one in windows] == (
        [expected] if expected else []
    )


async def test_the_plan_of_a_team_is_asked_when_the_key_has_none_of_its_own():
    asked = []
    none = refuses("no resource package", 1113)
    service = _answers(none, said({"limits": [HOUR]}), asked=asked)
    windows, is_team = await fetch_windows(ROOT, "key", transport=service)
    assert (len(windows), is_team) == (1, True)
    assert [one.url.query for one in asked] == [b"", b"type=2"]
    # The bare key, as these addresses take it.
    assert {one.headers["authorization"] for one in asked} == {"key"}


async def test_no_plan_is_no_fault_but_a_refused_key_is():
    none = refuses("no resource package", 1113)
    assert await fetch_windows(ROOT, "key", transport=_answers(none, none)) == (
        [],
        False,
    )
    wrong = refuses("wrong key", 1000)
    with pytest.raises(GlmRefusedError, match="wrong key"):
        await fetch_windows(ROOT, "key", transport=_answers(wrong, wrong))
    with pytest.raises(httpx.HTTPStatusError):
        await fetch_windows(ROOT, "key", transport=_answers(503))


async def test_the_card_that_expires_first_leads_and_one_without_an_end_is_last():
    soon = time.time() + 60
    lists = {
        "fiveHourResets": [card(1, None), card(2, soon * 1000), "no card"],
        "weekResets": [
            card(3, "2099-01-01 08:00:00"),
            card(4, soon + 60),
            card(5, "2020-01-01 00:00:00"),
            card(6, "2099-01-01 00:00:00", available=False),
            {"available": True},
        ],
    }
    cards = await list_cards(ROOT, "key", transport=_answers(said(lists)))
    assert [(one.kind, one.record_id) for one in cards] == [
        ("five_hour", 2),
        ("week", 4),
        ("week", 3),
        ("five_hour", 1),
    ]
    # Its times are those of Beijing.
    midnight = datetime(2099, 1, 1, tzinfo=timezone.utc).timestamp()
    assert cards[2].expires_at == midnight
    assert await list_cards(ROOT, "key", transport=_answers(said(None))) == []


@pytest.mark.parametrize(
    ("answer", "fault"),
    [
        (said(None), None),
        ({"success": True}, None),
        (refuses("used already"), GlmRefusedError),
        ({"code": 1302, "msg": "too many"}, GlmRefusedError),
        # None of these says whether the card is used.
        ({}, ValueError),
        (502, httpx.HTTPStatusError),
        (200, ValueError),
        (httpx.ReadTimeout("late"), httpx.ReadTimeout),
    ],
)
async def test_a_card_counts_as_used_only_when_the_service_says_so(answer, fault):
    asked = []
    service = _answers(answer, asked=asked)
    use = use_card(ROOT, "key", ResetCard("week", 7, "DIRECT"), transport=service)
    if fault is None:
        await use
    else:
        with pytest.raises(fault):
            await use
    # Never a second try.
    [request] = asked
    assert json.loads(request.content)["recordId"] == 7
