"""A list of steps is read as a whole, and every fault is named before any is done."""

import json

import pytest

from kohakuterrarium.computer.errors import StepListError
from kohakuterrarium.computer.steps.check import checked_region, checked_steps

SIZE = (400, 300)


def faults(raw, **kwargs) -> str:
    with pytest.raises(StepListError) as caught:
        checked_steps(raw, SIZE, **kwargs)
    return str(caught.value)


def test_values_come_out_clean_and_unused_fields_are_left_out():
    raw = [
        {"do": "click", "x": "40", "y": 0, "button": "", "with": None, "path": []},
        {"do": "drag", "path": [{"x": 1, "y": 2}, [3, 4]], "ms": 200},
        {"do": "wait", "until": {"still": True, "text": ""}},
        {"do": "scroll", "dy": 3.0},
        {"do": "type", "text": 42},
        {"do": "click", "text": "Close", "x": 0, "y": 0, "nth": 0, "count": 0},
        {"do": "repeat", "steps": [{"do": "up"}], "times": 0, "until": {"file": "/a"}},
    ]
    assert checked_steps(raw, SIZE) == [
        {"do": "click", "x": 40.0, "y": 0.0},
        {"do": "drag", "path": [(1.0, 2.0), (3.0, 4.0)], "ms": 200.0},
        {"do": "wait", "until": {"still": 400.0}},
        {"do": "scroll", "dy": 3},
        {"do": "type", "text": "42"},
        {"do": "click", "text": "Close"},
        {"do": "repeat", "steps": [{"do": "up"}], "until": {"file": "/a"}},
    ]


def test_a_list_may_come_as_json_text_or_as_one_step():
    step = {"do": "key", "keys": "ctrl+s"}
    assert checked_steps(json.dumps([step]), SIZE) == [step]
    assert checked_steps(step, SIZE) == [step]


@pytest.mark.parametrize("raw", [None, [], "", "click", "{", 3])
def test_no_list_is_refused(raw):
    assert "step" in faults(raw)


@pytest.mark.parametrize(
    ("step", "says"),
    [
        ({"do": "jump"}, "there is no 'jump'"),
        ({"do": "click", "x": 5}, "x and y belong together"),
        ({"do": "click", "x": 400, "y": 5}, "outside the screen (400x300)"),
        ({"do": "click", "x": -1, "y": 5}, "outside the screen"),
        ({"do": "click", "x": "nan", "y": 5}, "must be a number"),
        ({"do": "click", "path": [[1, 1]]}, "click has no path"),
        ({"do": "click", "nth": 2}, "nth goes with text"),
        ({"do": "click", "x": 5, "y": 5, "region": [0, 0, 9, 9]}, "region goes with"),
        ({"do": "click", "text": "a", "region": [900, 0, 9, 9]}, "outside the screen"),
        ({"do": "click", "button": "side"}, "button must be one of"),
        ({"do": "drag", "path": [[1, 1]]}, "two points or more"),
        ({"do": "drag", "path": [[1, 1], [900, 1]]}, "outside the screen"),
        ({"do": "drag", "path": [[1], [2]]}, "list of points"),
        ({"do": "drag"}, "drag needs path"),
        ({"do": "move"}, "either x and y, or path"),
        ({"do": "scroll", "dy": 0}, "needs dy or dx"),
        ({"do": "wait"}, "needs ms or until"),
        ({"do": "wait", "ms": -5}, "must not be negative"),
        ({"do": "wait", "until": {"window": "a", "text": "b"}}, "one condition"),
        ({"do": "check", "that": {"window": 7}}, "must be text"),
        ({"do": "repeat", "steps": [{"do": "down"}]}, "needs times or until"),
        (
            {"do": "repeat", "steps": [{"do": "down"}], "times": 0},
            "needs times or until",
        ),
        ({"do": "run", "code": "1", "language": "perl"}, "bash or python"),
        ({"do": "listen"}, "listen needs seconds"),
        ({"do": "listen", "seconds": 0}, "more than 0 seconds"),
        ("click", "is not an object"),
    ],
)
def test_each_fault_is_named(step, says):
    assert says in faults([step])


def test_faults_inside_nested_steps_carry_their_path():
    raw = [
        {"do": "down"},
        {"do": "hold", "keys": "shift", "steps": [{"do": "key", "keys": "a"}, {}]},
    ]
    assert "step 2.2" in faults(raw)


def test_many_faults_are_counted_not_listed():
    assert "and 4 more" in faults([{"do": "nothing"}] * 10)


def test_a_kind_the_place_cannot_do_is_refused():
    said = faults([{"do": "run", "code": "1"}], kinds=frozenset({"click"}))
    assert "there are click" in said


def test_a_region_is_cut_at_the_edge_and_refused_outside():
    assert checked_region([390, 290, 100, 100], SIZE) == (390, 290, 10, 10)
    assert checked_region([399, 299, 5, 5], SIZE) == (392, 292, 8, 8)
    assert checked_region([], SIZE) is None
    for raw in ([400, 0, 5, 5], [0, 0, 0, 5], [1, 2, 3], "all"):
        with pytest.raises(StepListError):
            checked_region(raw, SIZE)
