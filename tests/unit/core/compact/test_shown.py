"""What a compaction says to the user."""

from kohakuterrarium.core.compact.shown import (
    MEMORY_LINE,
    shown_summary,
    skipped_words,
)
from kohakuterrarium.core.memory.render import AFTER_SUMMARY, END

NOTES = f"\n\n{AFTER_SUMMARY}\n\n## plan\nSTEP-ONE\n\n{END}"


def test_the_notes_for_the_model_are_one_line_for_the_user():
    summary = "Goal \U0001f41f done"
    data = {"summary": summary + NOTES, "notes_chars": len(NOTES)}
    assert shown_summary(data) == f"{summary}\n\n*{MEMORY_LINE}*"


def test_a_summary_without_notes_or_with_a_wrong_count_stays_whole():
    assert shown_summary({"summary": "S"}) == "S"
    assert shown_summary({"summary": "S", "notes_chars": 0}) == "S"
    assert shown_summary({"summary": "S" + NOTES, "notes_chars": 7}) == "S" + NOTES
    assert shown_summary({}) == ""


def test_a_skipped_compaction_gives_its_reason_in_words():
    assert skipped_words("too_short") == "nothing to summarize yet"
    assert skipped_words("of a new kind") == "of a new kind"
    assert skipped_words("") == "skipped"
