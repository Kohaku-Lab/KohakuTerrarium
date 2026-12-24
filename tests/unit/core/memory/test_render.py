"""Unit tests for :mod:`kohakuterrarium.core.memory.render`."""

import pytest

from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.core.memory.model import (
    CODE,
    CREATURE,
    EARLIER,
    KEPT,
    OUTSIDE,
    USER,
    NoteChange,
    subagent_author,
)
from kohakuterrarium.core.memory.render import (
    END,
    PLAIN,
    READ_TOKENS,
    author_name,
    block_budget,
    excerpt,
    find_lines,
    first_line,
    list_lines,
    render_block,
)


def note(name: str, text: str, by: str = CREATURE, **facts) -> NoteChange:
    return NoteChange(name=name, text=text, by=by, at=0.0, **facts)


def test_the_budget_follows_a_small_window():
    assert block_budget(1_000_000) == 2000
    assert block_budget(16_000) == 1000
    assert block_budget(0) == 2000


def test_no_notes_no_block():
    assert render_block([], 2000, PLAIN) == ("", [])


def test_the_newest_comes_first_and_every_note_is_word_for_word():
    out, _ = render_block([note("a", "1\n2"), note("b", "3")], 2000, PLAIN)
    assert out == f"{PLAIN}\n\n## b\n3\n\n## a\n1\n2\n\n{END}"


def test_a_title_says_who_changed_the_note_and_that_it_may_repeat_a_page():
    out, _ = render_block([note("a", "x", USER, after_web=True)], 2000, PLAIN)
    assert (
        "## a (last changed by the user, written after reading outside pages)\nx" in out
    )
    assert author_name(subagent_author("explore")) == "sub-agent explore"
    assert author_name(CODE) == "a program"
    assert author_name("creature:ada") == "ada"
    assert author_name(OUTSIDE) == "someone who opened its file"
    assert author_name(CREATURE) == author_name(EARLIER) == ""


def test_a_note_too_long_comes_by_its_beginning_the_next_by_name():
    long = "\n".join(f"line {i} of a long plan" for i in range(2000))
    notes = [note("old", "\n first words\nmore"), note("long", long), note("new", "x")]
    out, whole = render_block(notes, 2000, PLAIN)
    assert whole == [notes[2]]
    assert text_tokens(out) < 2150
    shown = out.split("## long\n")[1].split("\n[The first ")[0]
    assert long.startswith(shown + "\n") and len(shown) > 5000
    assert f"[The first {len(shown)} of {len(long)} characters." in out
    assert "Notes to read when needed:\n- old: first words\n" in out


def test_text_without_line_breaks_and_with_wide_characters_keeps_the_budget():
    out, _ = render_block([note("a", "計畫" * 5000)], 1000, PLAIN)
    assert 900 < text_tokens(out) < 1100


def test_many_notes_do_not_grow_the_block_without_end():
    notes = [note(f"note-{i}", "x" * 300) for i in range(400)]
    out, _ = render_block(notes, 2000, PLAIN)
    assert text_tokens(out) < 4000
    assert "note-0" not in out and "more\n" in out
    assert "There are 400 notes." in out


def test_kept_notes_take_half_of_the_budget_at_most():
    kept = [note(f"k{i}", "word " * 700, where=KEPT) for i in range(3)]
    out, whole = render_block([note("a", "own")], 2000, PLAIN, kept=kept)
    assert out.index("## a") < out.index("## k2 (kept)")
    assert [c.name for c in whole] == ["a", "k2"] and "- k0 (kept): word" in out
    own = [note(f"n{i}", "word " * 700) for i in range(2)]
    out, whole = render_block(own, 2000, PLAIN, kept=kept)
    assert {c.name for c in whole} == {"n0", "n1"}
    assert list_lines(kept[:1]).startswith("- k0 (kept, 3500 characters")


def test_what_a_person_wrote_and_short_notes_go_before_a_long_one():
    kept = [
        note("rule", "short answers", OUTSIDE, where=KEPT),
        *(note(f"k{i}", "word " * 100, where=KEPT) for i in range(3)),
        note("log", "run 1\n" * 5000, where=KEPT),
    ]
    out, whole = render_block([], 2000, PLAIN, kept=kept)
    assert [n.name for n in whole] == ["rule", "k2", "k1", "k0"]
    assert "[The first " in out.split("## log")[1] and text_tokens(out) < 1300


def test_a_long_note_is_read_in_parts_without_a_gap():
    text = "\n".join(f"run {i} took {i * 7} s" for i in range(4000))
    assert excerpt("a\nb") == "a\nb"
    got, line = [], 1
    while line:
        part, _, said = excerpt(text, line).rpartition("\n[")
        got += part.split("\n")
        assert text_tokens(part) <= READ_TOKENS
        line = int(said.split("line ")[1].split(",")[0]) if "Read on" in said else 0
    assert "\n".join(got) == text
    assert "Line 1 is cut" in excerpt("word " * 50_000)


@pytest.mark.parametrize(
    ("words", "found"),
    [
        ("otter SRC", ["project"]),
        ("fly otter", ["project", "deploy"]),
        ("deploy", ["deploy"]),
        ("nothing", []),
    ],
)
def test_words_are_found_together_or_else_one_of_them(words, found):
    notes = [
        note("deploy", "to Fly", where=KEPT),
        note("project", "x\n" + "y " * 300 + "src/otter", where=KEPT),
    ]
    lines = find_lines(notes, words).splitlines()
    assert [line.split()[1] for line in lines] == found
    assert all("src/otter" in line for line in lines if "project" in line)


def test_the_first_line_is_the_first_with_words():
    assert first_line("\n\n  a \nb") == "a"
    assert first_line("x" * 100) == "x" * 80 + "..."
    assert first_line("") == ""


def test_the_list_has_one_line_per_note():
    lines = list_lines([note("a", "one\ntwo"), note("b", "x")]).splitlines()
    assert [line.split(" (")[0] for line in lines] == ["- b", "- a"]
    assert lines[1].endswith("): one") and "7 characters" in lines[1]
