"""What a finished call says on its folded line."""

import pytest

from kohakuterrarium.builtins.ktui.tool_bodies import MediaPlace, tool_summary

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
