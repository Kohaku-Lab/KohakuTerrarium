"""What the user reads of a change before allowing it: every argument, every line that goes
or comes, and a mark wherever something is left out."""

import pytest

from kohakuterrarium.builtins.ktui.change import change_lines
from kohakuterrarium.builtins.plugins.permgate.arguments import (
    MAX_VALUE_BYTES,
    shown_args,
)

LONG = "\n".join("abcdefg")


@pytest.mark.parametrize(
    "tool, args, context, lines",
    [
        (
            "edit",
            {"path": "a.py", "old": LONG, "new": LONG + "\nh", "replace_all": True},
            1,
            ["path: a.py", "replace_all: True", "⋯", "  g", "+ h"],
        ),
        (
            "edit",
            {"old": LONG, "new": "A" + LONG[1:-1] + "G"},
            1,
            ["- a", "+ A", "  b", "⋯", "  f", "- g", "+ G"],
        ),
        ("edit", {"old": "a\nb", "new": "a\nc"}, None, ["  a", "- b", "+ c"]),
        ("edit", {"old": "a", "new": ""}, 0, ["- a"]),
        # a line cannot pass for another one, nor hide what it does
        (
            "edit",
            {"old": "", "new": "- a\npath: b\n\u202ec"},
            0,
            ["+ - a", "+ path: b", "+ \\u202ec"],
        ),
        (
            "multi_edit",
            {
                "path": "a.py",
                "edits": [
                    {"old": "a", "new": "b", "replace_all": True},
                    {"old": "c", "new": "d"},
                ],
            },
            0,
            ["path: a.py", "1/2", "replace_all: True", "- a", "+ b"]
            + ["2/2", "- c", "+ d"],
        ),
        ("write", {"path": "a", "content": "x\n"}, 0, ["path: a", "+ x", "+ "]),
        ("write", {"path": "a", "content": ""}, 0, ["path: a", "content: "]),
        (
            "edit",
            {"path": "a", "diff": "@@ -1 +1 @@\n-x\n+y\n z"},
            0,
            ["path: a", "@@ -1 +1 @@", "-x", "+y", " z"],
        ),
        # no change of a file, or not all of it at hand: the arguments as they are
        ("bash", {"command": "ls", "content": "x"}, 0, None),
        ("multi_edit", {"path": "a", "edits": [{"old": "a"}]}, 0, None),
        ("edit", {"old": "a", "new": "b" * (MAX_VALUE_BYTES + 1)}, 0, None),
        (
            "multi_edit",
            {"edits": [{"old": "a", "new": "b" * (MAX_VALUE_BYTES + 1)}]},
            0,
            None,
        ),
    ],
)
def test_a_change_is_read_line_by_line(tool, args, context, lines):
    found = change_lines(tool, shown_args(args), context)
    assert (found and [text for text, _ in found]) == lines
