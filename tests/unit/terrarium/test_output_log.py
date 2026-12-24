"""What the log of a recipe member keeps, and what it gives back."""

import pytest

from kohakuterrarium.terrarium.output_log import OutputLogCapture


@pytest.mark.parametrize(
    ("size", "read", "expected"),
    [
        (3, lambda log: [e.content for e in log.get_entries()], ["b", "ran", "c"]),
        (
            9,
            lambda log: [e.content for e in log.get_entries(entry_type="activity")],
            ["ran"],
        ),
        (9, lambda log: log.get_text(last_n=2), "b\nc"),
    ],
    ids=["the oldest drops out", "one type", "activities are no text"],
)
async def test_what_a_full_or_filtered_log_gives(size, read, expected):
    log = OutputLogCapture(max_entries=size)
    await log.write("a")
    await log.write("b")
    log.on_activity("tool_done", "ran")
    await log.write_stream("c")
    await log.flush()
    assert read(log) == expected
