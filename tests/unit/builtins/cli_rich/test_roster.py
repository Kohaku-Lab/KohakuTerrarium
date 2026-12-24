"""The row of creatures: who has a place when there is little of it."""

import pytest

from kohakuterrarium.builtins.cli_rich.creature_status import CreatureStatus
from kohakuterrarium.builtins.cli_rich.roster import RosterWidget


def _row(width, *creatures, focus="alice"):
    """The row as text; a creature is its name, its state and what it has unread."""
    statuses = [
        CreatureStatus(
            creature_id=name, name=name, state=state, activity="", unread=unread
        )
        for name, state, unread in creatures
    ]
    widget = RosterWidget(get_statuses=lambda: statuses, get_focus_id=lambda: focus)
    return widget.render(width).plain


IDLE = [(f"idle{n}", "idle", 0) for n in range(6)]


def test_who_works_or_waits_always_has_a_place_and_the_rest_is_counted():
    row = _row(
        60, ("alice", "idle", 0), *IDLE, ("bob", "working", 0), ("carol", "waiting", 0)
    )
    assert all(name in row for name in ("▸alice", "bob ●", "carol ⚠"))
    assert row.index("carol") < row.index("alice")
    shown = sum(f"idle{n}" in row for n in range(6))
    assert shown < 6 and f"+{6 - shown} idle" in row


@pytest.mark.parametrize("width", [40, 80, 200])
def test_one_is_marked_as_the_one_in_view(width):
    creatures = [("alice", "working", 0), ("bob", "stopped", 0), *IDLE]
    assert _row(width, *creatures).count("▸") == 1
    assert "▸" not in _row(width, *creatures, focus="nobody")


@pytest.mark.parametrize(
    "unread, mark", [(3, "bob ●3 ○"), (500, "bob ●99+ ○"), (0, "bob ○")]
)
def test_what_is_unread_is_counted_only_for_those_not_in_view(unread, mark):
    row = _row(120, ("alice", "idle", 42), ("bob", "idle", unread))
    assert mark in row and "●42" not in row


def test_one_alone_needs_no_row():
    assert _row(80, ("alice", "idle", 0)).strip() == ""
