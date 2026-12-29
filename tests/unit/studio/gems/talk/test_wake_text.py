"""``studio/gems/talk/wake_text.py``."""

from datetime import datetime, timezone

import pytest

from kohakuterrarium.studio.gems.record.model import Gem, GemState
from kohakuterrarium.studio.gems.record.settings import GemSettings
from kohakuterrarium.studio.gems.rhythm.plan import EVENING, FIRST, LOOK, MORNING
from kohakuterrarium.studio.gems.talk.wake_text import shorter, wake_text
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
    assert "What runs now" not in text and "Your list:\n- empty" in text


@pytest.mark.parametrize(
    ("reasons", "news", "own"),
    [
        ([MORNING], [], True),
        ([LOOK], [], True),
        ([MORNING, "g1 is due: x"], [], False),
        ([MORNING], NEWS, False),
        ([EVENING], [], False),
    ],
)
def test_only_a_wake_for_nothing_in_particular_is_time_of_its_own(reasons, news, own):
    assert ("the time is yours" in _text(reasons=reasons, news=news)) is own


@pytest.mark.parametrize("reasons", [[FIRST], [MORNING, FIRST], [MORNING]])
def test_a_first_wake_speaks_to_the_user_also_when_it_is_tried_again(reasons):
    text, first = _text(reasons=reasons), FIRST in reasons
    assert ("looking at your page" in text) is first
    assert ("Your diary reaches nobody" in text) is not first


def test_what_others_have_in_hand_goes_with_the_moment():
    text = _text(others=["- Jade: mend the shop (session s4)"])
    assert "\n- Jade: mend the shop (session s4)\n" in text
    assert "Jade" not in shorter(text) and "Why: a" in shorter(text)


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
