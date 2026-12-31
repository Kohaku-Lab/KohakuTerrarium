"""Which process started which, as Windows tells it."""

import pytest

from kohakuterrarium.computer.windows.hand.programs.programs import without_later_ones

SHELL, TOOL = 100, 104


@pytest.mark.parametrize(
    ("began", "parent"),
    [
        ({SHELL: 5.0, TOOL: 6.0}, SHELL),
        ({SHELL: 5.0, TOOL: 5.0}, SHELL),
        # The one that started it has ended, and a later process has its id.
        ({SHELL: 7.0, TOOL: 6.0}, 0),
        # Windows does not tell of every process when it began.
        ({TOOL: 6.0}, SHELL),
        ({SHELL: 7.0}, SHELL),
    ],
)
def test_no_process_was_started_by_a_later_one(began, parent):
    found = without_later_ones({SHELL: 4, TOOL: SHELL}, lambda one: began.get(one, 0.0))
    assert found == {SHELL: 4, TOOL: parent}
