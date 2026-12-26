"""The message that a message of the user answers: sent, shown, and told to the model."""

import json
from pathlib import Path

import pytest

from kohakuterrarium.core.agent.turn.requests import quote_request
from kohakuterrarium.core.given.carried import carried
from kohakuterrarium.core.incoming.pointing import pointing_text
from kohakuterrarium.llm.message import (
    content_display_text,
    content_part_from_dict,
    content_parts_to_dicts,
)
from kohakuterrarium.studio.chat.conversation import user_words
from kohakuterrarium.studio.persistence.session_index.exchange import prompt_text
from kohakuterrarium.utils.wording.answered import (
    answered_in,
    answered_words,
    part_of_quote,
    quote_of,
    split_answered,
)

FIXTURES = Path(__file__).parents[3] / "fixtures"
CASES = json.loads((FIXTURES / "answered.json").read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("case", CASES)
def test_a_quote_is_the_same_as_that_of_the_page(case):
    given = dict(case["given"])
    said = quote_of(
        given["by"], given["text"], given.get("turn"), after=given.get("before", "")
    )
    assert said == case["said"]
    assert answered_words(said) == case["words"]


@pytest.mark.parametrize("letters", [159, 160, 161, 5000])
def test_a_long_message_is_not_told_whole(letters):
    text = quote_of("creature", "x" * letters)["text"]
    assert len(text) == min(letters, 160) and text.endswith("…") is (letters > 160)


@pytest.mark.parametrize(
    "said, told",
    [
        (
            {"by": "creature", "text": 'Say "yes"\n\nnow'},
            "your message: \"Say 'yes' now\"",
        ),
        (
            {"by": "creature", "text": "the second step", "chosen": True},
            'this part of your message: "the second step"',
        ),
        (
            {"by": "creature", "text": "Done.", "after": "Fix it"},
            'your message: "Done.", written after "Fix it"',
        ),
        ({"by": "user", "text": "Which tea?"}, 'their own message: "Which tea?"'),
        (
            {"by": "user", "name": "Mei", "text": "Which tea?"},
            'the earlier message of Mei: "Which tea?"',
        ),
        (
            {"by": "user", "files": ["a.png", "b.txt"]},
            "their own message with a.png, b.txt",
        ),
        (
            {"by": "creature", "tools": ["bash ×2", "edit"], "after": "Fix it"},
            'your message that called bash ×2, edit, written after "Fix it"',
        ),
        ({"by": "creature"}, "your message without words"),
        ({"by": "creature", "text": 7, "files": "x"}, "your message without words"),
    ],
)
def test_the_model_is_told_which_message_in_one_line(said, told):
    content = json.dumps({"target": "message", **said})
    assert pointing_text(content) == f"[The user replies to {told}]"


def test_what_a_client_sends_too_long_is_cut_for_the_model():
    said = {"target": "message", "by": "creature", "text": "word " * 5000}
    assert len(pointing_text(json.dumps(said))) < 500


SAID = quote_of("creature", "The kettle is on the stove, and the tea is in the box.")
SHOWN = "↳ The kettle is on the stove, and the tea is in the box."


@pytest.mark.parametrize("typed", [False, True])
@pytest.mark.parametrize(
    "read, shown",
    [
        (content_display_text, f"{SHOWN}\nThank you"),
        (user_words, f"{SHOWN}\nThank you"),
        # Where it stands for the message alone, the quote is no part of it.
        (prompt_text, "Thank you"),
        (quote_request, "Thank you"),
        (carried, {"files": [], "text": "Thank you", "quote": SAID}),
    ],
)
def test_an_answer_reads_as_one_wherever_messages_are_shown(typed, read, shown):
    content = [part_of_quote(SAID), {"type": "text", "text": "Thank you"}]
    if typed and read not in (user_words, prompt_text):
        content = [content_part_from_dict(part) for part in content]
    assert read(content) == shown


def test_it_is_taken_off_and_put_on_again():
    words = {"type": "text", "text": "Thank you"}
    file = {"type": "file", "file": {"name": "a.txt", "path": "/a.txt"}}
    quote, rest = split_answered([part_of_quote(SAID), words, file])
    assert quote == SAID and rest == [words, file]
    [again] = content_parts_to_dicts([content_part_from_dict(part_of_quote(quote))])
    assert answered_in(again) == SAID
    assert split_answered([words, file]) == (None, [words, file])
    assert split_answered("Thank you") == (None, "Thank you")
