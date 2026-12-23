"""``studio/gems/talk/places.py``."""

from pathlib import Path

from kohakuterrarium.studio.chat.record import ChatRecord, Link, Place
from kohakuterrarium.studio.gems.talk.places import places_prompt


def _record(*places):
    return ChatRecord(Path("x"), [Link("a", "discord")], list(places))


def test_a_gem_without_places_is_told_nothing():
    assert places_prompt(_record()) == ""


def test_each_kind_has_its_own_words():
    dm = Place("a", "1", "Ann", kind="mine", people={"7": "Ann"})
    work = Place("a", "2", "#work", "Office", people={"7": "Ann", "8": "Bo"})
    all_ = Place("a", "3", "#all", "Office", everybody=True, people={"7": "Ann"})
    mine = places_prompt(_record(dm))
    assert "in Discord too" in mine and "others write" not in mine
    groups = places_prompt(_record(work, all_))
    assert "too. Answer as always" not in groups
    assert "- #work (Discord Office): Ann, Bo\n" in groups
    assert "- #all (Discord Office): everybody there\n" in groups
    assert 'kt_send(to="#work")' in groups
    both = places_prompt(_record(dm, work))
    assert "Answer as always" in both and "- #work" in both
