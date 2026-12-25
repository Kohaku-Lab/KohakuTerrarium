"""Unit tests for :mod:`kohakuterrarium.core.memory.where`."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.core.memory.kept.notes import KeptHost, KeptNotes
from kohakuterrarium.core.memory.model import CREATURE, KEPT, SESSION, TEAM, USER
from kohakuterrarium.core.memory.store import NoteConflict, Notes
from kohakuterrarium.core.memory.where import (
    find_note,
    move_to_session,
    move_to_shared,
)


@pytest.fixture
def places(tmp_path):
    notes = Notes()
    agent = SimpleNamespace(
        config=SimpleNamespace(name="ada", memory={}, agent_path=None),
        executor=SimpleNamespace(_working_dir=tmp_path),
    )
    quiet = KeptHost(changed=lambda *_: None, noticed=lambda *_: None)
    return notes, KeptNotes(agent, notes, quiet)


async def test_the_note_of_the_session_is_found_first(places):
    notes, kept = places
    team = SimpleNamespace(get={"plan": SimpleNamespace(text="team")}.get)
    shared = {TEAM: team, KEPT: kept}
    await kept.write("plan", "kept", CREATURE)
    assert find_note(notes, {KEPT: kept}, "plan").text == "kept"
    assert find_note(notes, shared, "plan").text == "team"
    assert find_note(notes, shared, "plan", SESSION) is None
    assert find_note(notes, {}, "plan") is None
    notes.write("plan", "own", CREATURE)
    for where, text in (("", "own"), (KEPT, "kept"), (TEAM, "team")):
        assert find_note(notes, shared, "plan", where).text == text


async def test_keeping_a_note_moves_it(places):
    notes, kept = places
    own = notes.write("plan", "one", CREATURE)
    await move_to_shared(notes, kept, "plan", "one", USER, base=own.id)
    assert (notes.get("plan"), kept.get("plan").text) == (None, "one")
    notes.write("plan", "two", CREATURE)
    await move_to_shared(notes, kept, "plan", "three", CREATURE)
    assert (notes.get("plan"), kept.get("plan").text) == (None, "three")


async def test_a_kept_note_goes_back_into_the_session(places):
    notes, kept = places
    seen = await kept.write("plan", "one", CREATURE)
    await move_to_session(notes, kept, "plan", "one", USER, base=seen.id)
    assert (notes.get("plan").text, kept.get("plan")) == ("one", None)
    assert notes.unseen() == [], "the creature knows these words"
    news = await kept.write("new", "unread", USER)
    await move_to_session(notes, kept, "new", "unread", USER, base=news.id)
    assert [change.name for change in notes.unseen()] == ["new"]


async def test_nothing_is_lost_when_a_kept_note_cannot_go_back(places):
    notes, kept = places
    old = await kept.write("plan", "one", USER)
    await kept.write("plan", "two", USER)
    with pytest.raises(NoteConflict):
        await move_to_session(notes, kept, "plan", "one", USER, base=old.id)
    assert (notes.get("plan"), kept.get("plan").text) == (None, "two")
    notes.write("plan", "own", CREATURE)
    with pytest.raises(NoteConflict) as conflict:
        await move_to_session(notes, kept, "plan", "two", USER)
    assert conflict.value.current.text == "own"
    assert (notes.get("plan").text, kept.get("plan").text) == ("own", "two")


async def test_a_kept_note_of_that_name_is_replaced_only_when_seen(places):
    notes, kept = places
    await kept.write("plan", "kept", USER)
    own = notes.write("plan", "own", CREATURE)
    with pytest.raises(NoteConflict) as conflict:
        await move_to_shared(notes, kept, "plan", "own", USER, base=own.id)
    assert notes.get("plan") is own
    seen = conflict.value.current.id
    await move_to_shared(notes, kept, "plan", "own", USER, base=seen)
    assert (notes.get("plan"), kept.get("plan").text) == (None, "own")


async def test_words_nobody_has_read_stay_in_the_session(places):
    notes, kept = places
    notes.write("plan", "the user's", USER)
    await move_to_shared(notes, kept, "plan", "mine", CREATURE)
    assert notes.get("plan").text == "the user's"
    await move_to_shared(notes, kept, "plan", "new", USER, base=kept.get("plan").id)
    assert notes.get("plan").text == "the user's"
