"""The arguments of a tool as a person sees them: whole, but without what is written."""

import pytest

from kohakuterrarium.terminal.textual.tool_args import (
    format_args_detail,
    format_args_preview,
)

LONG = "describe-the-scene-" * 8


@pytest.mark.parametrize(
    "tool, args, detail",
    [
        (
            "custom",
            {"prompt": LONG, "count": 2, "content": "HIDDEN", "_token": "HIDDEN"},
            f"prompt={LONG}\ncount=2",
        ),
        ("send_message", {"channel": "review", "message": "HIDDEN"}, "channel=review"),
        (
            "write",
            {"file_path": "/tmp/x", "content": "HIDDEN", "mode": "HIDDEN"},
            "file_path=/tmp/x",
        ),
    ],
)
def test_all_is_shown_but_not_what_is_written_or_internal(tool, args, detail):
    assert format_args_detail(tool, args) == detail
    assert "HIDDEN" not in format_args_preview(tool, args)
