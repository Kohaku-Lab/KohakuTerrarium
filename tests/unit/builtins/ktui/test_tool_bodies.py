"""What a finished call says on its folded line."""

import pytest

from kohakuterrarium.builtins.ktui.tool_bodies import (
    MediaPlace,
    tool_body,
    tool_summary,
)

KEPT = "doc kelp version 1 kept in the session; nobody is looking"


@pytest.mark.parametrize(
    "action, output, server, where",
    [
        ("make", KEPT, None, "kt serve"),
        ("make", KEPT, "http://shed:8001", "http://shed:8001"),
        ("edit", "doc kelp is now version 2", None, "kt serve"),
        ("edit", "doc kelp stays at version 1", None, ""),
        ("read", "doc kelp version 1", None, ""),
        ("make", "the document is not kept: there is no session", None, ""),
    ],
)
def test_a_call_that_made_a_pearl_says_where_to_see_it(action, output, server, where):
    place = MediaPlace(server=server) if server else None
    said = tool_summary("canvas", {"action": action}, output, place)
    assert where in said if where else "kt serve" not in said


def test_an_answered_card_says_what_was_chosen():
    args = {"actions": [{"id": "low", "label": "Wait for low tide"}]}
    said = tool_summary("show_card", args, "action: low\nvalues: {}", None)
    assert said == "Wait for low tide"
    assert "tide" not in tool_summary("show_card", args, "shown", None)


def test_a_spawned_creature_is_named_and_not_shown_as_data():
    output = '{"name": "crab", "creature_id": "crab_1f", "status": "started"}'
    said = tool_summary("group_add_node", {"config_path": "x"}, output, None)
    assert "@crab" in said and "{" not in said


def test_the_title_of_several_edits_counts_them_all():
    edits = [{"old": "a", "new": "a\nb"}, {"old": "x\ny", "new": "z\ny"}]
    body = tool_body("multi_edit", {"path": "docs/a.md", "edits": edits}, "")
    title = "".join(span["text"] for span in body.children[0].spans)
    assert title == "a.md  +2 -1"
