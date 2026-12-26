"""Unit tests for :mod:`kohakuterrarium.core.scratchpad`."""

from kohakuterrarium.core.memory.model import CODE, CREATURE
from kohakuterrarium.core.scratchpad import (
    Scratchpad,
    split_saved,
)


def test_what_the_framework_keeps_for_itself_is_not_shown():
    sp = Scratchpad()
    for key in ("a", "__internal__", "__private", "public__"):
        sp.set(key, key)
    assert sp.to_dict() == {k: k for k in ("a", "__private", "public__")}
    assert "__internal__" in sp and len(sp) == 4


def test_the_session_hears_of_the_writes_of_code_alone():
    events = []
    sp = Scratchpad()
    sp.set_write_observer(lambda *event: events.append(event))
    sp.set_as("plan", "x", CREATURE)
    sp.set("k", "日本語")
    sp.delete("plan", CREATURE)
    sp.delete("k")
    sp.delete("missing")
    # The size is in bytes of UTF-8.
    assert events == [("k", "set", 9), ("k", "delete", 0)]


def test_a_session_that_cannot_take_the_news_stops_no_write():
    sp = Scratchpad()

    def _boom(*_a):
        raise RuntimeError("observer fail")

    sp.set_write_observer(_boom)
    sp.set("k", "v")
    assert sp.get("k") == "v"
    sp.delete("k")
    assert "k" not in sp


class TestNotesAndCodeEntries:
    def test_what_the_creature_writes_is_a_note_and_what_code_sets_is_not(self):
        sp = Scratchpad()
        sp.set("skills.enabled", "{}")
        sp.set_as("plan", "ship it", CREATURE)
        assert list(sp.notes.current()) == ["plan"]
        assert sp.to_dict() == {"plan": "ship it", "skills.enabled": "{}"}
        assert sp.get("plan") == "ship it" and "plan" in sp and len(sp) == 2

    def test_code_that_sets_a_note_changes_the_note(self):
        sp = Scratchpad()
        sp.set_as("goal", "open", CREATURE)
        sp.set("goal", "done")
        assert sp.notes.current()["goal"].by == CODE
        assert sp.saved_entries()["code"] == {}

    def test_a_note_cannot_shadow_what_code_keeps_under_the_name(self):
        sp = Scratchpad()
        sp.set("counter", 3)
        sp.set_as("counter", "4", CREATURE)
        assert sp.get("counter") == "4" and len(sp.notes) == 0

    def test_saved_entries_hold_code_and_what_came_from_an_older_session(self):
        changes, code = split_saved(
            {"plan": "x", "skills.enabled": "{}", "n": 3, "__private__": "no"}
        )
        sp = Scratchpad()
        sp.restore_code(code)
        sp.notes.load(changes)
        sp.set_as("new", "y", CREATURE)
        assert sp.saved_entries() == {
            "version": 1,
            "code": {"skills.enabled": "{}", "n": 3},
            "recorded": True,
            "earlier": {"plan": "x"},
            "files": [],
        }
