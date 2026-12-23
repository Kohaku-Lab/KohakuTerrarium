"""Unit tests for :mod:`kohakuterrarium.core.memory.model`."""

import pytest

from kohakuterrarium.core.memory.model import (
    CREATURE,
    NoteChange,
    check_name,
    event_pair,
    subagent_author,
)


@pytest.mark.parametrize("name", ["plan", "Phase 2: API", "計畫", "a/b.md", "x" * 200])
def test_any_one_line_name_is_accepted(name):
    assert check_name(f"  {name} ") == name


@pytest.mark.parametrize("name", ["", "   ", None, 3, "two\nlines", "x" * 201, "__k__"])
def test_a_name_no_note_can_have_is_refused(name):
    with pytest.raises(ValueError):
        check_name(name)


@pytest.mark.parametrize("text", ["the plan", None])
def test_a_change_read_from_its_event_is_the_same_change(text):
    change = NoteChange(
        name="plan",
        text=text,
        by=subagent_author("explore"),
        pair=(3, 2),
        secret="maybe",
        after_web=True,
        at=12.5,
        edited=text is not None,
    )
    event = {**change.payload(), "turn_index": 3, "branch_id": 2, "ts": 12.5}
    assert NoteChange.from_event(event) == change
    assert event["action"] == ("delete" if text is None else "write")


def test_an_unreadable_event_gives_no_change():
    assert NoteChange.from_event({"text": "x"}) is None
    assert NoteChange.from_event({"note": "a", "text": 5}) is None


def test_an_event_without_a_turn_belongs_to_no_pair():
    assert event_pair({"turn_index": 1, "branch_id": 1}) == (1, 1)
    for event in ({}, {"turn_index": 0, "branch_id": 0}, {"turn_index": 1}):
        assert event_pair(event) is None


def test_clients_get_text_author_and_the_id_to_edit_from():
    change = NoteChange(name="plan", text="x", by=CREATURE, at=1.0, id="abc")
    assert change.to_dict() == {
        "name": "plan",
        "text": "x",
        "where": "session",
        "by": "creature",
        "at": 1.0,
        "secret": "",
        "after_web": False,
        "change_id": "abc",
    }
