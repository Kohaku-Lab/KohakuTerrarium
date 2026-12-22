"""Unit tests for :mod:`kohakuterrarium.builtins.kt_ui.salvage`."""

import pytest

from kohakuterrarium.builtins.kt_ui.components import COMPONENTS
from kohakuterrarium.builtins.kt_ui.markup import convert_block
from kohakuterrarium.builtins.kt_ui.salvage import LEFT_OUT, salvage_spec
from kohakuterrarium.builtins.kt_ui.spec import SpecError, build_scope, validate_spec

BEFORE, AFTER = {"type": "text", "value": "a"}, {"type": "text", "value": "b"}


def _stack(*children) -> dict:
    return {"root": {"type": "stack", "children": [BEFORE, *children, AFTER]}}


def _left(node: dict) -> str:
    assert node["type"] == LEFT_OUT
    return f"{node['what']} left out: {node['why']}"


def test_a_sound_spec_is_the_strict_result():
    spec = {**_stack(), "state": {"n": 1}, "computed": {"m": "n + 1"}}
    assert salvage_spec(spec) == validate_spec(spec)


@pytest.mark.parametrize("name", COMPONENTS)
def test_one_wrong_prop_leaves_the_siblings(name):
    spec = _stack({"type": name, "nonsense": 1})
    with pytest.raises(SpecError, match="nonsense"):
        validate_spec(spec)
    first, wrong, last = salvage_spec(spec).spec["root"]["children"]
    assert (first, last) == (BEFORE, AFTER)
    if name == "tab":
        wrong = wrong["children"][0]
    assert _left(wrong).startswith(f"{name} left out: it has no “nonsense”")


@pytest.mark.parametrize(
    ("node", "said"),
    [
        (
            {"type": "chart", "kind": "donut", "series": []},
            "chart left out: kind cannot be “donut” (bar, stacked,",
        ),
        (
            {"type": "slider", "label": "Seats", "bind": "seats", "min": 1, "max": 5},
            "slider Seats left out: this block has no state named “seats”",
        ),
        ({"type": "nope"}, "nope left out: there is no such component"),
        ({"type": "stat", "label": "{{ n }}"}, "stat left out: value is required"),
        (
            {"type": "steps", "items": ["x", {"title": "y", "status": "z"}]},
            "steps left out: items[1]: a step status is one of",
        ),
        ("words", "component left out: must be a component object"),
    ],
)
def test_the_reason_is_a_sentence(node, said):
    spec = {**_stack(node), "state": {"n": 1}}
    assert _left(salvage_spec(spec).spec["root"]["children"][1]).startswith(said)


def test_a_wrong_layout_component_keeps_its_children():
    card = {"type": "card", "tone": "x", "title": "Plan", "children": [BEFORE, AFTER]}
    note, *kept = salvage_spec(_stack(card)).spec["root"]["children"][1]["children"]
    assert _left(note) == "card Plan left out: it has no “tone”"
    assert kept == [BEFORE, AFTER]


def test_a_wrong_tab_keeps_its_place():
    good = {"type": "tab", "label": "Good", "children": [BEFORE]}
    tabs = {"type": "tabs", "children": [{"type": "tab", "children": []}, good, AFTER]}
    drawn = salvage_spec(_stack(tabs)).spec["root"]["children"][1]
    assert drawn["type"] == "tabs"
    first, second, third = drawn["children"]
    assert first["type"] == "tab" and second == good
    assert _left(first["children"][0]) == "tab left out: label is required"
    assert third["type"] == LEFT_OUT


def test_what_is_wrong_with_the_block_itself_is_said_above_it():
    spec = {
        **_stack({"type": "text", "value": "{{ total }}"}),
        "state": {"n": 1},
        "computed": {"total": "n +", "twice": "n * 2"},
        "colour": "red",
    }
    validated = salvage_spec(spec)
    *notes, root = validated.spec["root"]["children"]
    assert [n["what"] for n in notes] == ["colour", "let total"]
    assert root["children"][1]["type"] == "text"
    scope = build_scope(validated, {})
    assert scope["total"] is None and scope["twice"] == 2


def test_more_wrong_components_than_errors_are_reported():
    wrong = [{"type": "nope"}] * 40
    children = salvage_spec(_stack(*wrong)).spec["root"]["children"]
    assert [c["type"] for c in children] == ["text", *[LEFT_OUT] * 40, "text"]


@pytest.mark.parametrize("spec", [[], {"state": {}}, _stack(*[BEFORE] * 2001)])
def test_what_is_no_block_is_refused(spec):
    with pytest.raises(SpecError):
        salvage_spec(spec)


def test_a_wrong_component_inside_each_is_said_there():
    block = '<ui><each items="[1, 2]"><chart kind="donut" series={[]}/></each></ui>'
    root = salvage_spec(convert_block(block)).spec["root"]
    assert root["type"] == "each" and root["child"]["type"] == LEFT_OUT
