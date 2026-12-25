"""A model is not sent to a tool that it does not have."""

import pytest

from kohakuterrarium.llm.tools.description import fitting

SAYS = "Search files. Use it to find text. Not for names - use glob or tree."


@pytest.mark.parametrize(
    ("there", "end"),
    [
        ({"glob", "tree"}, "Not for names - use glob or tree."),
        ({"glob"}, "Not for names - use glob."),
        (set(), "Use it to find text."),
    ],
)
def test_the_advice_names_only_tools_that_are_there(there, end):
    said = fitting(SAYS, there)
    assert said.startswith("Search files. Use it to find text.") and said.endswith(end)


def test_advice_that_names_no_tool_stays():
    said = "Ask. Use it to decide. Not for news - use a plain answer."
    assert fitting(said, set()) == said
