"""Unit tests for :mod:`kohakuterrarium.studio.gems.view`."""

import pytest

from kohakuterrarium.llm.deferred_provider import DeferredLLMProvider
from kohakuterrarium.utils.refusal import Refusal
from kohakuterrarium.studio.gems.record.model import Gem, GemState
from kohakuterrarium.studio.gems.record.settings import GemSettings
from kohakuterrarium.studio.manage.record.work import WorkItem
from kohakuterrarium.studio.gems.rhythm.plan import HAPPENED, causes
from kohakuterrarium.studio.gems.talk.reasons import (
    ASKED,
    CHAT,
    CUT,
    LETTER,
    heard,
    trouble,
    why,
)
from kohakuterrarium.studio.gems.talk.kinds import TROUBLE, WHY, WORDS
from kohakuterrarium.studio.gems.view import diary_entry
from kohakuterrarium.utils.timing.happenings import Happening

DAY = 86400.0


@pytest.mark.parametrize("chosen", ["", "look at the tests"])
def test_every_reason_of_the_plan_has_a_kind(chosen):
    state = GemState(last_wake=DAY, failures=1, chosen_at=DAY, chosen_for=chosen)
    items = [
        WorkItem("w1", "tidy up"),
        WorkItem("w2", "a: b", wake={"kind": "daily", "at": "08:30"}),
    ]
    gem = Gem("ruby", "Ruby", settings=GemSettings(rhythm="steady"), state=state)
    gem.settings.slots = ["09:00", "13:00", "21:00"]
    found = {
        w["kind"]: w["text"] for c in causes(gem, items, DAY) for w in [why(c.reason)]
    }
    assert "other" not in found
    assert found["chosen"] == chosen and found["item"] == "a: b"
    assert {"morning", "look", "day", "again", "list"} <= set(found)


def test_a_reason_nobody_knows_keeps_its_words():
    assert why(ASKED) == {"kind": "asked", "text": ""}
    assert why("something else") == {"kind": "other", "text": "something else"}


@pytest.mark.parametrize("what", ["charging", "unplugged", "tag", "arrived", "left"])
def test_what_happened_on_the_phone_has_words_of_its_own(what):
    named = "" if what in ("charging", "unplugged") else "home"
    told = why(HAPPENED + Happening("phone", what, DAY, named).said())
    assert told == {"kind": what, "text": named}
    assert WHY[f"{what}Text" if named else what] in WORDS


def test_news_is_told_by_what_happened_and_where():
    def news(kind, title="", **more):
        return {"kind": kind, "title": title, "session": "s", **more}

    told = [
        news("ended", "Fix the sum"),
        news("ended", "Fix the sum"),
        news("ended"),
        news("asks", "Which: a, or b?"),
        news("failed", "x" * 300),
        news("message"),
        news("message", place="discord:1"),
    ]
    reasons = heard(told)
    assert reasons[:2] == [LETTER, CHAT]
    kinds = {w["kind"]: w["text"] for w in map(why, reasons)}
    assert set(kinds) == {"letter", "chat", "ended", "asks", "failed"}
    assert kinds["ended"] == "Fix the sum, s" and kinds["asks"] == "Which: a, or b?"
    assert len(kinds["failed"]) < 100
    (many,) = heard([news("ended", f"no {n}") for n in range(9)])
    assert why(many)["text"] == "no 0, no 1, no 2 +6"


@pytest.mark.parametrize(
    "error, kind",
    [
        ("Connection error.", "away"),
        ("Connection refused", "away"),
        ("Request timed out.", "away"),
        ("Error code: 529 - {'error': 'Overloaded'}", "away"),
        ("Error code: 429 - {'error': {'code': 'insufficient_quota'}}", "limit"),
        ("Rate limit reached for the model", "limit"),
        ("Error code: 401 - {'error': 'bad key'}", "key"),
        ("Error code: 400 - {'error': 'no such field'}", "other"),
    ],
)
def test_an_error_of_the_model_has_a_kind_and_keeps_its_words(error, kind):
    assert trouble(error) == {"kind": kind, "text": error}


def test_every_refusal_of_its_model_has_words_for_the_user():
    for refused in ("key", "credit", "limit", "model", "address", "context", "content"):
        said = Refusal(refused, "Acme", model="m", said="No.").plain()
        found = trouble(said)
        assert found["text"] == "No."
        assert TROUBLE[found["kind"]] in WORDS


@pytest.mark.parametrize(
    ("last", "repeats"),
    [
        ("The dentist moved your visit. I told you so.", False),
        ("The dentist moved your visit, call before Monday.", True),
        ("I fixed count.py in your project (not committed).", False),
        ("牙醫把 1/12 的約改期了。", True),
        ("The dentist moved your visit to 17:00.", False),
        ("牙醫把 1/13 的約改期了。", False),
        ("牙醫的約改期了。count.py 我修好了（改動還沒 commit）。", False),
        ("", True),
    ],
)
def test_last_words_that_say_something_new_are_no_repetition(last, repeats):
    sent = "The dentist moved your visit to 18:30. Call them before Monday.\n牙醫把 1/12 的約改期了，1/4 前要打電話改約。"
    told = {"reasons": [ASKED], "error": "", "said": last}
    did = [{"do": "wrote", "text": last}, {"do": "told", "text": sent}]
    assert diary_entry({**told, "did": did})["repeats"] is repeats
    assert diary_entry({**told, "did": did[:1]})["repeats"] is False


def test_what_stopped_a_wake_is_told_as_its_kind():
    entry = diary_entry({"reasons": [ASKED], "error": CUT})
    assert entry["trouble"] == {"kind": "cut", "text": ""}
    assert trouble("bad key") == {"kind": "other", "text": "bad key"}
    assert trouble("") is None
    with pytest.raises(RuntimeError) as failed:
        DeferredLLMProvider("no key")._raise()
    assert trouble(str(failed.value)) == {"kind": "model", "text": ""}
