"""``studio/gems/talk/wake_text.py``."""

from datetime import datetime, timezone

import pytest

from kohakuterrarium.studio.gems.record.model import Gem, GemState
from kohakuterrarium.studio.gems.record.settings import GemSettings
from kohakuterrarium.studio.gems.rhythm.plan import (
    EVENING,
    FIRST,
    LOOK,
    MORNING,
    WEEK,
)
from kohakuterrarium.studio.gems.talk.wake_text import wake_text
from kohakuterrarium.studio.manage.record.entries import ITEMS_SHOWN
from kohakuterrarium.studio.manage.record.work import WorkItem

NOW = datetime(2027, 1, 5, 9, tzinfo=timezone.utc).timestamp()
NEWS = [{"kind": "failed", "session": "", "title": "", "creature": "x"}]


def _text(**over):
    gem = Gem(id="r", name="R", settings=GemSettings(timezone="Asia/Taipei"))
    gem.state = GemState(error=over.pop("error", ""))
    values = {"since": None, "news": [], "items": [], "states": {}}
    values["reasons"] = ["a", "a", "b"]
    return wake_text(gem, now=NOW, **{**values, **over})


def test_a_quiet_wake_has_only_what_applies():
    text = _text(since=NOW - 60)
    assert text.startswith(
        "You wake up. It is Tuesday, 2027-01-05 17:00.\nWhy: a\nWhy: b\n"
    )
    for absent in ("This was due", "did not finish", "What happened", "results"):
        assert absent not in text
    assert "What runs now" not in text and "The list you share:\n- empty" in text


DUE = "g1 is due: x"


@pytest.mark.parametrize(
    ("reasons", "news", "parts"),
    [
        ([FIRST], [], "hello"),
        ([MORNING, FIRST], NEWS, "hello"),
        ([MORNING], [], "brief"),
        ([MORNING, DUE], [], "task brief"),
        ([MORNING, LOOK], NEWS, "task brief"),
        ([LOOK], [], "ahead quiet"),
        ([LOOK], NEWS, "task quiet"),
        ([DUE], [], "task quiet"),
        ([EVENING], [], "evening quiet"),
        ([WEEK], [], "week"),
    ],
)
def test_a_wake_is_asked_for_what_its_time_is_for(reasons, news, parts):
    marks = {
        "hello": "looking at your page",
        "brief": "morning\nbrief",
        "ahead": "think ahead",
        "evening": "The day of your user ends",
        "week": "A week is over.",
        "task": "Take care of what woke you",
        "quiet": "a single dash",
    }
    text = _text(reasons=reasons, news=news)
    assert {part for part, mark in marks.items() if mark in text} == set(parts.split())


def test_of_what_nobody_opened_the_newest_are_told():
    text = _text(unopened=[f"finding {n} " + "x" * 300 for n in range(7)])
    assert "has not opened them" in text and "- and 2 older ones" in text
    assert '- "finding 0' in text and "finding 5" not in text
    assert max(map(len, text.splitlines())) < 200


def test_news_and_entries_are_told_and_long_ones_cut():
    news = [
        {
            "kind": "asks",
            "session": "s1",
            "title": "Tests",
            "creature": "worker",
            "text": "Blue?",
            "question": "q7",
            "choices": ["Yes", "No"],
        },
        *NEWS,
    ]
    items = [
        WorkItem("g1", "gone", state="done"),
        WorkItem(
            "g2", "fix", source="user", session="s1", session_path="/s1", note="n"
        ),
        WorkItem("g3", "wait", session="s2", session_path="/s2"),
    ]
    text = _text(news=news, items=items, states={"/s1": "worker running"})
    assert (
        '- s1 "Tests": worker asks, answer with kt_send to q7 > "Blue?" [Yes | No]'
        in text
    )
    assert "- x has failed; kt_look shows how far it came\n" in text
    assert "g1" not in text
    assert "- g2 [open] fix (from the user) | n | session s1: worker running\n" in text
    assert "session s2: not running" in text

    many = [WorkItem(f"g{n}", "x") for n in range(ITEMS_SHOWN + 5)]
    text = _text(news=news * 15, items=many)
    assert "5 older entries are left out" in text and "- g4 " not in text
    assert "10 earlier events are left out" in text
