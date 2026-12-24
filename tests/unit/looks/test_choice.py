"""Which look a new creature gets when only some are left."""

import pytest

from kohakuterrarium.looks import own_looks, pick

ALL = list(own_looks())


def but(*names):
    return [name for name in ALL if name not in names]


@pytest.mark.parametrize(
    "near, taken, elsewhere, gets",
    [
        pytest.param(but("jade"), [], [], {"jade"}, id="none-twice-in-a-session"),
        pytest.param([], but("jade", "kt"), [], {"jade", "kt"}, id="not-of-a-gem"),
        pytest.param(but("jade"), ["jade"], [], {"jade"}, id="of-a-gem-before-twice"),
        pytest.param(
            ["sapphire"], but("lapis", "jade"), [], {"jade"}, id="not-one-much-alike"
        ),
        pytest.param([], [], but("coral"), {"coral"}, id="spread-over-sessions"),
        pytest.param([*ALL, *but("onyx")], [], [], {"onyx"}, id="again-in-turn"),
        pytest.param(
            2 * but("kohaku", "jade") + ["jade"], [], [], {"jade"}, id="never-kohaku"
        ),
    ],
)
def test_the_look_left_for_a_new_creature(near, taken, elsewhere, gets):
    assert {pick(near, taken, elsewhere) for _ in range(20)} <= gets
