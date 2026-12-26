"""Unit tests for :mod:`kohakuterrarium.core.memory.store`."""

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
)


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
    def test_the_creature_sees_a_foreign_change_before_it_changes_the_note(self, notes):
        for name, act, left in (
            ("a", lambda: notes.write("a", "again mine", CREATURE), "again mine"),
            ("b", lambda: notes.edit("b", "user's", "x", CREATURE), "the x"),
            ("c", lambda: notes.delete("c", CREATURE), None),
        ):
            notes.write(name, "mine", CREATURE)
            notes.write(name, "the user's", USER)
            with pytest.raises(NoteConflict) as refused:
                act()
            assert refused.value.current.text == "the user's"
            assert texts(notes)[name] == "the user's"
            act()
            assert texts(notes).get(name) == left
        # Words it remembers, and the user has replaced: it is shown the new ones.
        notes.write("d", "mine", CREATURE)
        notes.write("d", "the user's", USER)
        with pytest.raises(NoteConflict):
            notes.edit("d", "mine", "x", CREATURE)

    def test_an_edit_replaces_exactly_one_place(self, notes):
        notes.write("plan", "a b a", CREATURE)
        with pytest.raises(ValueError, match="2 times in the note, which says:\na b a"):
            notes.edit("plan", "a", "x", CREATURE)
        with pytest.raises(ValueError, match="is not in"):
            notes.edit("plan", "", "x", CREATURE)
        with pytest.raises(ValueError, match="no note 'other'"):
            notes.edit("other", "a", "x", CREATURE)
        assert notes.edit("plan", "b", "c", CREATURE).text == "a c a"

    def test_seen_on_a_branch_that_is_gone_is_not_seen(self, notes, talk):
        talk.live = [(1, 1), (2, 1)]
        note = notes.write("plan", "user", USER)
        notes.mark_seen([note], notes.now())
        talk.live = [(1, 1), (2, 2)]
        with pytest.raises(NoteConflict):
            notes.write("plan", "x", CREATURE)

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

    def test_notes_of_an_older_session_are_known(self, notes):
        notes.load([NoteChange(name="old", text="x", by=EARLIER)])
        assert notes.unseen() == []

    def test_seen_is_reported_once_with_its_turn(self, notes, talk):
        note = notes.write("plan", "x", CODE)
        notes.mark_seen([note], notes.now())
        notes.mark_seen([note], notes.now())
        assert talk.seen == [([note.id], (1, 1))]


class TestOutsideText:
    @pytest.mark.parametrize(
        ("tool", "outside"),
        [
            ("web_fetch", True),
            ("browser_snapshot", True),
            ("mcp_call", True),
            ("read", False),
        ],
    )
    def test_a_note_written_after_reading_outside_text_says_so(
        self, notes, talk, tool, outside
    ):
        assert notes.write("a", "x", CREATURE).after_web is False
        notes.tool_used(tool)
        assert notes.write("a", "x", CREATURE).after_web is outside
        assert notes.write("u", "x", USER).after_web is False
        talk.live = [(1, 1), (2, 1)]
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
