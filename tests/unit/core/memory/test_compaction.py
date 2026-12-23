"""Unit tests for :mod:`kohakuterrarium.core.memory.compaction`."""

from dataclasses import replace
from types import SimpleNamespace

from kohakuterrarium.core.memory.compaction import (
    NOTES_CHARS,
    NotedSummary,
    notes_reserve,
    with_notes,
    without_notes,
)
from kohakuterrarium.core.memory.model import CREATURE, KEPT, USER, NoteChange
from kohakuterrarium.core.memory.render import AFTER_SUMMARY, END
from kohakuterrarium.core.session import Session
from kohakuterrarium.llm.message import create_message

WINDOW = 200_000


def _agent(*changes: NoteChange) -> SimpleNamespace:
    session = Session(key="k")
    session.scratchpad.notes.load(changes)
    return SimpleNamespace(session=session)


def _change(name, text, turn, by=CREATURE):
    return NoteChange(name=name, text=text, by=by, pair=turn and (turn, 1))


def _edit(name, text, turn):
    return replace(_change(name, text, turn), edited=True)


def test_the_notes_are_those_of_the_summarized_turns_and_of_the_user():
    agent = _agent(
        _change("plan", "one", 1),
        _change("plan", "two", 2),
        _change("wish", "x", None, USER),
    )
    noted = with_notes(agent, "S", [[1, 1]], WINDOW)
    text = noted.text
    assert text == f"S\n\n{AFTER_SUMMARY}\n\n## wish (last changed by the user)\nx" + (
        f"\n\n## plan (written in the last turn summarized)\none\n\n{END}"
    )
    assert noted.added == len(text) - 1
    newest = with_notes(agent, "S", None, WINDOW).text
    assert "two" in newest and "one" not in newest


def test_what_the_block_shows_counts_as_seen_there():
    agent = _agent(_change("wish", "x", None, USER))
    notes = agent.session.scratchpad.notes
    assert len(notes.unseen()) == 1
    noted = with_notes(agent, "S", {(1, 1), (2, 1)}, WINDOW)
    assert len(notes.unseen()) == 1  # nothing is shown before the splice
    noted.mark_seen(agent)
    assert notes.unseen() == []


def test_a_note_shown_by_its_name_is_not_seen():
    agent = _agent(
        _change("wish", "x" * 9000, None, USER), _change("plan", "y" * 6900, 1)
    )
    noted = with_notes(agent, "S", None, WINDOW)
    noted.mark_seen(agent)
    assert "- wish: " in noted.text
    (wish,) = agent.session.scratchpad.notes.unseen()
    assert wish.name == "wish" and agent.session.scratchpad.notes.was_told(wish)


def test_kept_notes_stand_behind_those_of_the_session():
    agent = _agent(_change("plan", "one", 1))
    kept = {
        name: NoteChange(name=name, text=text, by="creature:b", where=KEPT, at=1e9)
        for name, text in {"long": "x" * 9000, "build": "uv"}.items()
    }
    agent.kept_notes = SimpleNamespace(place_name=KEPT, current=lambda: kept)
    noted = with_notes(agent, "S", [[1, 1]], WINDOW)
    assert (
        "summarized)\none\n\n## build (kept since 2001-09-09, last changed by b)"
        in (noted.text)
    )
    assert [c.name for c in noted.whole] == ["plan", "build"]
    assert [c.name for c in noted.named] == ["long"]
    assert notes_reserve(agent, WINDOW) > 1000


def test_without_notes_or_session_the_summary_is_unchanged():
    assert with_notes(_agent(), "S", None, WINDOW) == NotedSummary("S")
    assert with_notes(SimpleNamespace(), "S", None, WINDOW) == NotedSummary("S")
    assert (
        notes_reserve(SimpleNamespace(), WINDOW) == notes_reserve(_agent(), WINDOW) == 0
    )


def test_the_reserve_never_passes_the_budget():
    assert 0 < notes_reserve(_agent(_change("a", "short", 1)), WINDOW) < 50
    assert notes_reserve(_agent(_change("a", "x" * 90_000, 1)), WINDOW) == 2000


def test_the_notes_are_cut_from_a_copy_of_an_earlier_summary():
    noted = with_notes(_agent(_change("plan", "one", 1)), "S", None, WINDOW)
    summary = create_message("assistant", noted.text)
    summary.metadata = {NOTES_CHARS: noted.added}
    plain = create_message("user", "hello")
    cut = without_notes([summary, plain])
    assert [m.content for m in cut] == ["S", "hello"]
    assert summary.content == noted.text and cut[1] is plain


def test_a_length_that_no_longer_fits_the_text_cuts_nothing():
    message = create_message("assistant", "a summary somebody rewrote")
    message.metadata = {NOTES_CHARS: 5}
    assert without_notes([message]) == [message]


def test_a_note_older_than_a_change_in_the_summary_is_not_called_right():
    agent = _agent(_change("settings", "spool /srv/old\nlog-06 done", 6))
    notes = agent.session.scratchpad.notes
    notes.load([_edit("settings", "spool /srv/old\nlog-09 done", 9)])
    path = [[turn, 1] for turn in range(1, 10)]
    text = with_notes(agent, "The spool is now /srv/new.", path, WINDOW).text
    assert "The spool is now /srv/new." in text and "spool /srv/old" in text
    assert "the memory is right" not in text
    assert "tells of a later change, the change holds" in text
    assert (
        "## settings (written 3 turns before the last one summarized, "
        "edited in the last turn summarized)\n"
    ) in text


def test_the_age_counts_the_summarized_turns_of_the_branch():
    agent = _agent(_change("plan", "one", 2), _change("wish", "x", None, USER))
    agent.session.scratchpad.notes.load([_edit("wish", "xy", 3)])
    text = with_notes(agent, "S", [[1, 1], [2, 1], [4, 2], [3, 1]], WINDOW).text
    assert "## plan (written 2 turns before the last one summarized)\none" in text
    assert "## wish (edited 1 turn before the last one summarized)\nxy" in text


def test_a_block_with_the_former_words_is_cut_too():
    block = "\n\n[Your memory at this point, word for word. x]\n\n[End of memory]"
    message = create_message("assistant", "S" + block)
    message.metadata = {NOTES_CHARS: len(block)}
    assert without_notes([message])[0].content == "S"
