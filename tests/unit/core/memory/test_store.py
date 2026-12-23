"""Unit tests for :mod:`kohakuterrarium.core.memory.store`."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.core.memory.model import (
    CODE,
    CREATURE,
    EARLIER,
    KEPT,
    USER,
    NoteChange,
)
from kohakuterrarium.core.memory.store import (
    NoteConflict,
    Notes,
    NotesHost,
    notes_of,
)
from kohakuterrarium.core.session import Session


class Talk:
    """A conversation the notes follow: its live pairs and what was reported."""

    def __init__(self) -> None:
        self.live = [(1, 1)]
        self.changed: list[str] = []
        self.seen: list[tuple[list[str], tuple | None]] = []


HOST = NotesHost(
    path=lambda talk: set(talk.live),
    pair=lambda talk: talk.live[-1] if talk.live else None,
    changed=lambda talk, change: talk.changed.append(change.name),
    seen=lambda talk, ids, pair: talk.seen.append((ids, pair)),
)


@pytest.fixture
def talk():
    return Talk()


@pytest.fixture
def notes(talk):
    notes = Notes()
    notes.bind(talk, HOST)
    return notes


def texts(notes: Notes) -> dict[str, str]:
    return {name: note.text for name, note in notes.current().items()}


class TestBranches:
    def test_notes_are_those_of_the_live_branch(self, notes, talk):
        notes.write("plan", "one", CREATURE)
        talk.live = [(1, 1), (2, 1)]
        notes.write("plan", "two", CREATURE)
        notes.write("extra", "only here", CREATURE)

        talk.live = [(1, 1), (2, 2)]  # turn 2 is run again
        assert texts(notes) == {"plan": "one"}
        notes.delete("plan", CREATURE)
        assert texts(notes) == {}

        talk.live = [(1, 1), (2, 1)]  # and the first attempt is looked at again
        assert texts(notes) == {"plan": "two", "extra": "only here"}

    def test_what_the_user_changes_counts_on_every_branch(self, notes, talk):
        talk.live = [(1, 1), (2, 1)]
        notes.write("budget", "300", USER)
        talk.live = [(1, 2)]
        assert texts(notes) == {"budget": "300"}

    def test_the_state_of_earlier_turns_leaves_later_changes_out(self, notes, talk):
        notes.write("plan", "one", CREATURE)
        talk.live = [(1, 1), (2, 1)]
        notes.write("plan", "two", CREATURE)
        assert notes.at({(1, 1)})["plan"].text == "one"

    def test_the_last_changed_note_is_last(self, notes):
        for name in ("a", "b", "a"):
            notes.write(name, name, CREATURE)
        assert list(notes.current()) == ["b", "a"]

    def test_agents_that_share_a_session_share_every_change(self, notes, talk):
        other = Talk()
        notes.bind(other, HOST)
        notes.bind(other, HOST)
        talk.live, other.live = [(4, 1)], [(9, 3)]
        change = notes.write("plan", "x", CREATURE)
        assert change.pair is None
        talk.live, other.live = [(1, 2)], [(1, 1)]
        assert texts(notes) == {"plan": "x"}
        assert (talk.changed, other.changed) == (["plan"], ["plan"])

    def test_an_agent_that_is_gone_no_longer_counts(self, notes, talk):
        other = Talk()
        notes.bind(other, HOST)
        del other
        assert notes.write("plan", "x", CREATURE).pair == (1, 1)


class TestWriting:
    def test_an_edit_replaces_exactly_one_place(self, notes):
        notes.write("plan", "a b a", CREATURE)
        with pytest.raises(ValueError, match="2 times in the note, which says:\na b a"):
            notes.edit("plan", "a", "x", CREATURE)
        with pytest.raises(ValueError, match="is not in"):
            notes.edit("plan", "", "x", CREATURE)
        with pytest.raises(ValueError, match="no note 'other'"):
            notes.edit("other", "a", "x", CREATURE)
        assert notes.edit("plan", "b", "c", CREATURE).text == "a c a"

    def test_the_creature_sees_a_foreign_change_before_it_writes_over_it(
        self, notes, talk
    ):
        notes.write("plan", "mine", CREATURE)
        notes.write("plan", "the user's", USER)
        with pytest.raises(NoteConflict) as refused:
            notes.write("plan", "again mine", CREATURE)
        assert refused.value.current.text == "the user's"
        assert texts(notes) == {"plan": "the user's"}
        assert notes.write("plan", "again mine", CREATURE).text == "again mine"

    def test_edit_and_delete_need_the_foreign_change_seen_too(self, notes):
        for name, act in (
            ("a", lambda: notes.edit("a", "user", "x", CREATURE)),
            ("b", lambda: notes.delete("b", CREATURE)),
        ):
            notes.write(name, "user", USER)
            with pytest.raises(NoteConflict):
                act()
            assert act()

    def test_seen_on_a_branch_that_is_gone_is_not_seen(self, notes, talk):
        talk.live = [(1, 1), (2, 1)]
        note = notes.write("plan", "user", USER)
        notes.mark_seen([note], notes.now())
        talk.live = [(1, 1), (2, 2)]
        with pytest.raises(NoteConflict):
            notes.write("plan", "x", CREATURE)

    def test_a_client_does_not_write_over_a_change_it_does_not_show(self, notes):
        first = notes.write("plan", "one", CREATURE)
        notes.write("plan", "two", CREATURE)
        with pytest.raises(NoteConflict) as refused:
            notes.write("plan", "typed", USER, base=first.id)
        assert refused.value.current.text == "two"
        with pytest.raises(NoteConflict):
            notes.delete("plan", USER, base=first.id)
        base = refused.value.current.id
        assert notes.write("plan", "typed", USER, base=base).text == "typed"

    def test_there_is_no_limit_on_the_number_of_notes(self, notes):
        for i in range(150):
            notes.write(f"n{i}", "x", CREATURE)
        assert len(notes) == 150

    def test_a_key_is_masked_except_in_what_the_user_typed(self, notes):
        key = "sk-" + "a1B2" * 8
        kept = notes.write("a", f"use {key}", CREATURE)
        assert key not in kept.text and kept.secret == "masked"
        typed = notes.write("b", f"use {key}", USER)
        assert typed.text == f"use {key}" and typed.secret == "maybe"

    def test_clear_deletes_every_note(self, notes):
        notes.write("a", "x", CREATURE)
        notes.write("b", "x", USER)
        assert notes.clear(USER) == 2
        assert texts(notes) == {}

    def test_deleting_what_is_not_there_records_nothing(self, notes, talk):
        assert notes.delete("a", CREATURE) is False
        assert talk.changed == []

    def test_a_failing_recorder_does_not_lose_the_note(self):
        def fail(*_):
            raise OSError("full")

        notes, talk = Notes(), Talk()
        host = NotesHost(path=HOST.path, pair=HOST.pair, changed=fail, seen=HOST.seen)
        notes.bind(talk, host)
        notes.write("plan", "x", CREATURE)
        assert texts(notes) == {"plan": "x"}


class TestUnseen:
    def test_only_the_newest_foreign_change_of_a_note_is_unseen(self, notes):
        notes.write("mine", "x", CREATURE)
        notes.write("plan", "one", USER)
        last = notes.write("plan", "two", USER)
        assert notes.unseen() == [last]
        notes.mark_seen([last], notes.now())
        assert notes.unseen() == []

    def test_a_deletion_matters_only_for_a_note_the_creature_knew(self, notes):
        notes.write("known", "x", CREATURE)
        notes.write("unknown", "x", USER)
        notes.delete("known", USER)
        notes.delete("unknown", USER)
        assert [(c.name, c.text) for c in notes.unseen()] == [("known", None)]

    def test_notes_of_an_older_session_are_known(self, notes):
        notes.load([NoteChange(name="old", text="x", by=EARLIER)])
        assert notes.unseen() == []

    def test_seen_is_reported_once_with_its_turn(self, notes, talk):
        note = notes.write("plan", "x", CODE)
        notes.mark_seen([note], notes.now())
        notes.mark_seen([note], notes.now())
        assert talk.seen == [([note.id], (1, 1))]


class TestOutsideText:
    @pytest.mark.parametrize("tool", ["web_fetch", "browser_snapshot", "mcp_call"])
    def test_a_note_written_after_reading_outside_text_says_so(self, notes, talk, tool):
        assert notes.write("a", "x", CREATURE).after_web is False
        notes.tool_used(tool)
        assert notes.write("a", "x", CREATURE).after_web is True
        assert notes.write("u", "x", USER).after_web is False
        talk.live = [(1, 1), (2, 1)]
        assert notes.write("a", "x", CREATURE).after_web is False

    def test_a_local_tool_does_not_count(self, notes):
        notes.tool_used("read")
        assert notes.write("a", "x", CREATURE).after_web is False


def test_an_edit_leaves_the_rest_of_a_note_as_old_as_it_was(notes, talk):
    assert notes.age(notes.write("plan", "a b", CREATURE)) == (0, 0)
    talk.live += [(2, 1), (3, 1)]
    edited = notes.edit("plan", "b", "c", CREATURE)
    talk.live.append((4, 2))
    assert notes.age(edited) == (3, 1)
    assert notes.age(edited, {(1, 1), (2, 1), (3, 1)}) == (2, 0)
    assert notes.age(notes.write("plan", "d", CREATURE)) == (0, 0)
    assert notes.age(notes.write("plan", "e", USER)) is None
    assert notes.age(notes.write("plan", "f", USER)) is None


def test_a_note_edited_on_a_branch_has_the_age_it_has_there(notes, talk):
    notes.write("plan", "a", CREATURE)
    talk.live.append((2, 1))
    notes.write("plan", "b", CREATURE)
    talk.live = [(1, 1), (2, 2), (3, 1)]
    assert notes.age(notes.edit("plan", "a", "c", CREATURE)) == (2, 0)


def test_loading_keeps_what_is_here_and_adds_what_is_not(notes, talk):
    mine = notes.write("a", "x", CREATURE)
    notes.load([mine, NoteChange(name="b", text="y", by=USER)], [("s", None)])
    assert texts(notes) == {"a": "x", "b": "y"}
    assert talk.changed == ["a"]


def test_notes_of_an_agent_come_from_its_session():
    session = Session(key="k")
    assert notes_of(SimpleNamespace(session=session)) is session.scratchpad.notes
    assert notes_of(SimpleNamespace()) is None


def test_a_change_of_a_kept_note_is_not_loaded_but_what_was_read_is():
    notes = Notes()
    kept = NoteChange(name="k", text="x", by=CREATURE, where=KEPT, id="kept:1:k")
    notes.load([kept], [(kept.id, None)])
    assert len(notes) == 0
    assert notes.has_seen(kept) and notes.seen_ids() == [kept.id]
    other = NoteChange(name="k", text="y", by=CREATURE, where=KEPT, id="kept:2:k")
    assert not notes.has_seen(other), "kept words count as read only once read"
    notes.mark_told([other], None)
    assert notes.was_told(other) and not notes.was_read(other.id)
