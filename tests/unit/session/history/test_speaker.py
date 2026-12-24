"""A frame that is not known shows in lists, or hides what the user wrote."""

import pytest

from kohakuterrarium.session.history.speaker import said_in


@pytest.mark.parametrize(
    ("text", "way", "by", "words"),
    [
        ("Count the files", "", "", "Count the files"),
        ("[draft] a poem", "", "", "[draft] a poem"),
        ("[Channel 'c' from human, id ab12cd]: Hi", "", "", "Hi"),
        ("[Channel 'c' from Opal, id ab12cd]: Hi", "channel", "Opal", "Hi"),
        ("[output-wire from swe] Done.", "output-wire", "swe", "Done."),
        (
            "[output-wire from swe] (turn-end signal, no content)",
            "output-wire",
            "swe",
            "",
        ),
        ("[direct from Codex, an agent outside KT] Hi", "direct", "Codex", "Hi"),
        (
            "[direct from lead] Read it\n\n[Files in the folder of lead: a.md = C:/a.md]"
            "\n[Your written answer is sent back to lead.]",
            "direct",
            "lead",
            "Read it",
        ),
        ("[Sub-agent explore_1 output]\nFound", "event", "", "Found"),
        ("My words\n\n[The server restarted while you …]", "", "", "My words"),
        ("My words\n\n[output-wire from swe] Done.", "", "", "My words"),
        (
            "[output-wire from swe] Done.\n\n[output-wire from opal] Me too.",
            "output-wire",
            "swe, opal",
            "Done.\n\nMe too.",
        ),
        (
            "[output-wire from swe] Done.\n\n[Channel 'c' from human, id ab12cd]: Hi",
            "",
            "",
            "Hi",
        ),
    ],
)
def test_who_said_it_and_what(text, way, by, words):
    said = said_in(text)
    assert (said.way, said.by, said.text) == (way, by, words)


def test_a_text_that_nobody_typed_is_not_the_user():
    assert not said_in("The backup is done", inbound=True).by_user
