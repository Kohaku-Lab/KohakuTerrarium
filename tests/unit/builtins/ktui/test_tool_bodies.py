"""What a finished call says on its folded line."""

import pytest

from kohakuterrarium.terminal.ktui.view.calls.tool_bodies import (
    tool_body,
    tool_summary,
)

KEPT = "doc kelp version 1 kept in the session; nobody is looking"


@pytest.mark.parametrize(
    "action, output, kept",
    [
        ("make", KEPT, True),
        ("edit", "doc kelp is now version 2", True),
        ("edit", "doc kelp stays at version 1", False),
        ("read", "doc kelp version 1", False),
        ("make", "the document is not kept: there is no session", False),
    ],
)
def test_a_call_that_made_a_pearl_says_where_to_see_it(action, output, kept):
    said = tool_summary("canvas", {"action": action}, output)
    assert ("/pearls" in said) is kept


def test_a_spawned_creature_is_named_and_not_shown_as_data():
    output = '{"name": "crab", "creature_id": "crab_1f", "status": "started"}'
    said = tool_summary("group_add_node", {"config_path": "x"}, output, None)
    assert "@crab" in said and "{" not in said


def test_the_title_of_several_edits_counts_them_all():
    edits = [{"old": "a", "new": "a\nb"}, {"old": "x\ny", "new": "z\ny"}]
    body = tool_body("multi_edit", {"path": "docs/a.md", "edits": edits}, "")
    title = "".join(span["text"] for span in body.children[0].spans)
    assert title == "a.md  +2 -1"
