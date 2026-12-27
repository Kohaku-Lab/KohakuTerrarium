"""What a title is made of: the first words, a compaction, or what a model is given."""

import pytest

from kohakuterrarium.core.conversation.elide import TOOL_FEEDBACK_KIND
from kohakuterrarium.studio.sessions.summary import sources

MESSAGES = [
    {"role": "user", "content": "x", "metadata": {"kind": TOOL_FEEDBACK_KIND}},
    {"role": "user", "content": "  Refactor   the\nparser module  "},
    {"role": "assistant", "content": "Done refactoring."},
    {"role": "user", "content": "Now add tests"},
    {"role": "assistant", "content": "Added 12 tests."},
]


def test_one_line_collapses_strips_quotes_and_cuts_on_a_word():
    assert sources.one_line('  "a\n\tb"  ') == "a b"
    cut = sources.one_line("alpha beta gamma delta", limit=12)
    assert cut == "alpha beta…"
    assert len(cut) <= 12
    assert sources.one_line("x" * 30, limit=10) == "x" * 9 + "…"
    assert sources.one_line("") == ""


@pytest.mark.parametrize(
    "said, title",
    [
        ([], ""),
        (["word " * 40], sources.one_line("word " * 40, sources.HEURISTIC_LIMIT)),
        # Who sent it is not what it is about.
        (["[Channel 'design' from human, id ae2b5f]: Draw a map."], "Draw a map."),
        (["[direct from Opal] Tidy the notes"], "Tidy the notes"),
        # A sticker says nothing of it either.
        (["[sticker: Cat hugs you]"], ""),
        (
            ["[sticker: Cat hugs you]", "Tidy the notes [sticker: Dog is tired]"],
            "Tidy the notes",
        ),
    ],
)
def test_the_first_words_of_somebody_name_a_session(said, title):
    messages = [{"role": "user", "content": text} for text in said]
    assert sources.heuristic_text(messages) == title


def test_what_a_tool_answered_does_not_name_a_session():
    assert sources.heuristic_text(MESSAGES) == "Refactor the parser module"


@pytest.mark.parametrize(
    "summary, title",
    [
        ("   ", ""),
        (
            "## The user builds a parser. They asked for tests.",
            "The user builds a parser.",
        ),
        ("用户在写解析器。然后", "用户在写解析器。"),
        # A heading is not what the text is about, unless there is nothing else.
        (
            "### Current Goal\nPlan the pond\nfor the fish\n\n### Progress\n- [DONE] x",
            "Plan the pond for the fish",
        ),
        ("### Goal\n\n- Dig. Then fill.\n", "Dig."),
        ("### Goal\n### Progress\n", "Goal"),
    ],
)
def test_the_first_sentence_of_a_compaction_names_a_session(summary, title):
    assert sources.compaction_text(summary) == title


def test_llm_request_carries_opening_compaction_and_latest_exchanges():
    first = "Write a parser"
    request = sources.llm_request(MESSAGES, "earlier work on lexing", first)
    assert request[0] == {"role": "system", "content": sources.SUMMARY_PROMPT}
    body = request[1]["content"]
    assert body.startswith("Opening request:\nWrite a parser")
    assert "Summary of earlier context:\nearlier work on lexing" in body
    assert "User: Now add tests\nAssistant: Added 12 tests." in body
    assert body.endswith(sources.LLM_MARKER)
    # The opening request is among the latest exchanges: it is not said twice.
    short = sources.llm_request(MESSAGES)[1]["content"]
    assert "Summary of earlier context" not in short
    assert "Opening request" not in short and short.count("Refactor") == 1
