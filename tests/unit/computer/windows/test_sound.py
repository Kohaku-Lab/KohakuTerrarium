"""Which processes are recorded, as Windows gives one with those it started itself."""

import pytest

from kohakuterrarium.computer.windows.sound.programs import heard_with


def _times_heard(recorded: set[int], process: int, parents: dict[int, int]) -> int:
    return (process in recorded) + (parents.get(process) in recorded)


@pytest.mark.parametrize(
    ("chosen", "parents", "running"),
    [
        (set(), {2: 1}, {1}),
        (set(), {2: 1, 3: 2}, {1, 2, 3}),
        (set(), {2: 1, 3: 2, 4: 3, 5: 1}, {1, 2, 3, 4, 5}),
        # its parent has ended, or was never one of the desk
        (set(), {3: 2, 4: 3}, {3, 4}),
        (set(), {3: 9, 4: 9}, {3, 4}),
        # one that is recorded has ended, and the one it started plays on
        ({2}, {3: 2}, {3}),
        # the user began to use one that was recorded
        ({2}, {2: 1, 3: 1}, {3}),
    ],
)
def test_every_program_is_heard_once(chosen, parents, running):
    recorded = heard_with(chosen, running, parents)
    heard = {one: _times_heard(recorded, one, parents) for one in running}
    assert set(heard.values()) == {1}, heard
    others = parents.keys() - running
    assert not recorded & others, "one that is none of the creature's is heard"


def test_nothing_is_recorded_for_what_has_ended():
    assert heard_with({1, 2}, set(), {}) == set()
