"""Unit tests for :mod:`kohakuterrarium.core.compact.words`.

The fault: after a compaction the creature no longer has what its user asked for,
or takes a question as open that the user has answered.
"""

import json

from kohakuterrarium.core.compact.text import summary_input
from kohakuterrarium.core.compact.words import with_words, without_words, words_in
from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.llm.message import create_message

ROOMY = 10_000


def _asked(question, answer, wait=True):
    call = {
        "id": "ask_1",
        "type": "function",
        "function": {
            "name": "ask",
            "arguments": json.dumps({"title": question, "wait": wait}),
        },
    }
    return [
        create_message("assistant", "", tool_calls=[call]),
        create_message("tool", answer, tool_call_id="ask_1", name="ask"),
    ]


def _summary(text):
    return create_message("assistant", text, metadata={"compact_summary": True})


def test_words_and_answers_survive_every_later_summary():
    messages = [
        create_message("user", "Dates as YYYY-MM-DD.\n\n- also in reports"),
        create_message("assistant", "Noted."),
        create_message("user", "one job ended", metadata={"kind": "tool_results"}),
        create_message("user", "from a peer", metadata={"kind": "inbound_message"}),
        *_asked("Which port?", "8765"),
    ]
    words = words_in(messages)
    assert len(words) == 2
    assert words[0] == "Dates as YYYY-MM-DD.\n\n- also in reports"
    assert "Which port?" in words[1] and words[1].endswith("8765")

    first = with_words("### Current Goal\nReports", words, ROOMY)
    later = [_summary(first), create_message("user", "Now in German.")]
    assert words_in(later) == [*words, "Now in German."]
    # The summarizer reads them once, not again inside the summary before.
    assert "8765" not in summary_input(later)
    assert without_words(first) == "### Current Goal\nReports"


def test_an_unanswered_question_is_no_word_of_the_user():
    assert words_in(_asked("Which port?", "(no answer yet; q_1 stays open)")) == []
    assert words_in(_asked("Which port?", "Asked, id q_1.", wait=False)) == []


def test_the_newest_words_stay_when_the_room_is_short():
    words = [f"wish number {number} " + "x" * 200 for number in range(40)]
    budget = 600
    summary = with_words("S", words, budget)
    kept = words_in([_summary(summary)])
    assert 0 < len(kept) < len(words)
    assert kept == words[-len(kept) :]
    assert text_tokens(summary) <= budget + 5
    assert with_words("S", words, 0) == "S"


def test_a_long_message_keeps_its_beginning_and_its_end():
    (word,) = words_in([create_message("user", "FIRST " + "x" * 9000 + " LAST")])
    assert word.startswith("FIRST") and word.endswith("LAST") and len(word) < 2100


def test_a_tool_result_names_its_call_across_slices():
    call = {
        "id": "r",
        "type": "function",
        "function": {"name": "read", "arguments": '{"path": "a.py"}'},
    }
    messages = [
        create_message("assistant", "", tool_calls=[call]),
        create_message("tool", "content of a", tool_call_id="r"),
    ]
    assert "[tool read a.py]: content of a" in summary_input(messages)
