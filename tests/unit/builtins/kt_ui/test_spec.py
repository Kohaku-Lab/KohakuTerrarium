"""kt.ui specs: what is refused and where, the order of computed values, the JSON schema."""

import json
from pathlib import Path

import pytest

from kohakuterrarium.builtins.kt_ui.spec import (
    MAX_SPEC_BYTES,
    SpecError,
    build_scope,
    json_schema,
    validate_spec,
)

SOURCES = json.loads(
    (Path(__file__).parents[3] / "fixtures" / "kt_ui_sources.json").read_text("utf-8")
)
BILL = {
    "title": "Bill {{ people }}",
    "state": {"total": 120, "people": 3, "tip": 10, "note": ""},
    "computed": {
        "each": "round(subtotal / people, 2)",
        "subtotal": "total + total * tip / 100",
    },
    "root": {
        "type": "stack",
        "children": [
            {"type": "slider", "label": "Tip", "bind": "tip", "min": 0, "max": 30},
            {"type": "stat", "label": "Each", "value": "{{ fmt(each, 2) }}"},
            {
                "type": "each",
                "items": "range(people)",
                "as": "n",
                "child": {"type": "text", "value": "#{{ n + 1 }} of {{ index }}"},
            },
            {
                "type": "form",
                "send": "note",
                "children": [{"type": "text_input", "bind": "note"}],
            },
            {
                "type": "button",
                "label": "Go",
                "send": "result",
                "set": {"tip": "tip + 5"},
                "data": {"each": "{{ each }}"},
                "visible": "{{ total > 0 }}",
            },
        ],
    },
}


def _errors(spec):
    with pytest.raises(SpecError) as info:
        validate_spec(spec)
    return dict(info.value.errors)


def _stack(*nodes, **spec):
    return {**spec, "root": {"type": "stack", "children": list(nodes)}}


def test_a_good_spec_says_what_it_sends_and_in_which_order_it_computes():
    validated = validate_spec(BILL)
    assert validated.send_names == {"note", "result"}
    assert validated.interactive is True
    assert validated.computed_order == ["subtotal", "each"]
    assert validated.spec["version"] == 1 and validated.layout == "inline"
    assert build_scope(validated)["each"] == 44
    scope = build_scope(validated, {"people": 0})
    assert (scope["each"], scope["subtotal"]) == (None, 132)
    text = validate_spec({"root": {"type": "text", "value": "hi"}})
    assert text.interactive is False and text.send_names == set()


GOOD = [
    *(
        {"type": kind, "value": 1 if kind == "progress" else "x", "tone": tone}
        for kind in ("callout", "badge", "stat", "progress")
        for tone in ("neutral", "info", "tip", "success", "warning", "danger")
    ),
    {"type": "tabs", "children": [{"type": "tab", "label": "One", "children": []}]},
    {"type": "chart", "kind": "bar", "labels": ["a"], "series": [{"data": [1]}]},
    {"type": "chart", "kind": "bar", "src": "a.csv", "x": "a", "y": ["b"]},
    {"type": "table", "src": "data/{{ q }}.csv"},
    {"type": "link", "href": "https://example.org/s?q={{ q }}", "label": "Docs"},
    {"type": "link", "href": "{{ q }}"},
    {"type": "gallery", "items": ["/a.png", {"src": "data:image/png;base64,AA"}]},
    {"type": "compare", "items": [{"title": "A", "pros": ["p"], "cons": []}]},
    {"type": "quiz", "question": "Q", "options": [{"value": "b"}], "answer": "b"},
    {"type": "timer", "mode": "stopwatch"},
    {"type": "math", "value": "\\frac{a}{b}"},
    {"type": "copy", "value": "pip install {kt}"},
]


def test_good_components_are_taken_as_they_are():
    raw = {"type": "html", "source": "<b>{{ raw }}</b>"}
    validated = validate_spec(_stack(*GOOD, raw, state={"q": ""}))
    assert validated.spec["root"]["children"][-1]["source"] == raw["source"]


DEEP = {"label": "d"}
for _ in range(14):
    DEEP = {"label": "d", "children": [DEEP]}

WRONG = [
    # the component, where in it the fault is, words of the reason
    ({"type": "widget"}, ".type", "unknown component"),
    ({"type": "number", "bind": "missing"}, ".bind", "not a key of 'state'"),
    ({"type": "slider", "bind": "x", "min": "a", "max": 1}, ".min", "number"),
    ({"type": "grid", "columns": 20, "children": []}, ".columns", "<= 12"),
    ({"type": "button", "label": "b", "send": "bad name"}, ".send", "message name"),
    ({"type": "button", "label": "b", "set": {"no": "1"}}, ".set.no", "not a key"),
    ({"type": "text", "value": "{{ ghost }}"}, ".value", "unknown name 'ghost'"),
    ({"type": "text", "value": "a", "colour": "red"}, ".colour", "unknown prop"),
    ({"type": "tabs", "children": [{"type": "divider"}]}, ".children[0]", "'tab'"),
    ({"type": "select", "bind": "x", "options": [3]}, ".options[0]", "option"),
    ({"type": "each", "items": "range(", "child": {"type": "divider"}}, ".items", ""),
    ({"type": "steps", "items": [{"title": "a", "status": "z"}]}, ".items[0]", ""),
    ({"type": "steps", "items": [3]}, ".items[0]", "a step is"),
    ({"type": "timeline", "items": [{"date": "2026"}]}, ".items[0]", "timeline entry"),
    ({"type": "tree", "items": [{"children": []}]}, ".items[0]", "tree node is"),
    ({"type": "tree", "items": [{"label": "x", "children": "no"}]}, ".items[0]", ""),
    ({"type": "tree", "items": [DEEP]}, ".items[0]", "levels deep"),
    ({"type": "tree", "items": ["leaf"] * 501}, ".items", "at most 500 nodes"),
    ({"type": "table"}, ".rows", "is required"),
    ({"type": "table", "columns": [{"key": "a", "format": "money"}], "rows": []},)
    + (".columns[0]", "format is one of"),
    ({"type": "table", "columns": [{"key": "b", "digits": 11}], "rows": []},)
    + (".columns[0]", "digits"),
    ({"type": "table", "src": "data:text/csv,a"}, ".src", "in the working directory"),
    ({"type": "chart", "kind": "bar"}, ".series", "is required"),
    ({"type": "chart", "kind": "bar", "src": "{{ ghost }}.csv"}, ".src", "'ghost'"),
    ({"type": "chart", "kind": "funnel", "series": []}, ".kind", "one of"),
    ({"type": "callout", "value": "x", "tone": "error"}, ".tone", "one of"),
    ({"type": "progress", "value": 1, "style": "pie"}, ".style", "one of"),
    ({"type": "icon", "name": "unicorn"}, ".name", "one of"),
    ({"type": "accordion", "children": []}, ".title", "is required"),
    ({"type": "link", "href": "javascript:alert(1)"}, ".href", "http://"),
    ({"type": "link", "href": "ftp://x.org/{{ x }}"}, ".href", "http://"),
    ({"type": "link", "href": "{{ x }}/path"}, ".href", "http://"),
    ({"type": "gallery", "items": [{"alt": "x"}]}, ".items[0]", "src string"),
    ({"type": "gallery", "items": ["/a.png"] * 49}, ".items", "at most 48"),
    ({"type": "compare", "items": []}, ".items", "1-6 items"),
    ({"type": "compare", "items": [{"title": "A", "pros": "f"}]}, ".items[0]", "list"),
    ({"type": "quiz", "question": "Q", "options": ["a", "b"], "answer": "c"},)
    + (".answer", "one of the options"),
    ({"type": "timer", "label": "t"}, ".seconds", "needs 'seconds'"),
    ({"type": "html", "source": "x" * (48 * 1024 + 1)}, ".source", "the limit is"),
    ({"type": "rating", "bind": "x", "max": 11}, ".max", "<= 10"),
]


@pytest.mark.parametrize("node, place, why", WRONG, ids=lambda part: str(part)[:40])
def test_what_is_wrong_is_named_with_its_place(node, place, why):
    errors = _errors(_stack({"type": "divider"}, node, state={"x": 1}))
    assert why in errors[f"root.children[1]{place}"]
    assert all(path.startswith("root.children[1]") for path in errors)


@pytest.mark.parametrize(
    "spec, place, why",
    [
        ([], "spec", "must be an object"),
        ({}, "root", "is required"),
        ({"version": 2}, "version", "must be 1"),
        ({"layout": "wide"}, "layout", "inline"),
        ({"extra": 1}, "extra", "unknown top-level key"),
        ({"state": {"and": 1}}, "state.and", "identifier"),
        ({"state": {"__ui": {}}}, "state.__ui", "reserved"),
        ({"state": {"x": 1}, "computed": {"x": "1"}}, "computed.x", "already a key"),
        ({"computed": {"y": 3}}, "computed.y", "expression string"),
        ({"computed": {"z": "nope +"}}, "computed.z", "bad expression"),
        ({"computed": {"a": "b + 1", "b": "a"}}, "computed.a", "dependency cycle"),
        ({"title": "x" * (MAX_SPEC_BYTES + 1)}, "spec", "limit"),
    ],
    ids=lambda part: str(part)[:40],
)
def test_what_is_wrong_with_the_block_itself(spec, place, why):
    assert why in _errors(spec)[place]


def test_the_variable_of_each_is_known_only_inside():
    text = {"type": "text", "value": "{{ item }}"}
    errors = _errors(_stack({"type": "each", "items": "[1]", "child": text}, text))
    assert list(errors) == ["root.children[1].value"]


def test_not_more_than_twenty_faults_are_told():
    assert len(_errors(_stack(*[{"type": "nope"}] * 50))) == 20


def _with_source(src):
    return [
        {"type": "image", "src": src},
        {"type": "gallery", "items": [src]},
        {"type": "table", "src": src},
        {"type": "chart", "kind": "bar", "src": src},
    ]


def test_a_file_is_a_path_and_nothing_else():
    for src in SOURCES["files"]:
        validate_spec(_stack(*_with_source(src)))
    for src in SOURCES["refused"]:
        assert list(_errors(_stack(*_with_source(src)))) == [
            "root.children[0].src",
            "root.children[1].items[0]",
            "root.children[2].src",
            "root.children[3].src",
        ], src


def test_the_schema_agrees_with_the_validator():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads(json.dumps(json_schema()))
    jsonschema.Draft202012Validator.check_schema(schema)
    validator = jsonschema.Draft202012Validator(schema)
    assert not list(validator.iter_errors(BILL))
    bad = {"root": {"type": "text", "value": "x", "colour": "red"}}
    assert list(validator.iter_errors(bad))
    assert list(validator.iter_errors({"root": {"type": "unknown"}}))
