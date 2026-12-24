"""What the editor is told of an entry: its options, and what is wrong with it."""

import json

import pytest

from kohakuterrarium.bootstrap.subagents import unused_settings
from kohakuterrarium.core.config.load import parse_subagent_config


@pytest.mark.parametrize(
    "asked, options, warning",
    [
        (
            {"type": "custom", "module": "crew.sided", "class_name": "Sided"},
            "limit",
            "",
        ),
        (
            {"type": "custom", "module": "crew.broken", "class_name": "Broken"},
            "ratio",
            "",
        ),
        (
            {"type": "custom", "module": "crew.plain", "class_name": "Plain"},
            "window",
            "",
        ),
        ({"type": "custom"}, "", "missing_module"),
        ({"type": "custom", "module": "ghost.mod"}, "", "module_not_found"),
        ({"type": "package", "module": "ghost.mod"}, "", "module_not_found"),
        ({"type": "garbage"}, "", ""),
        # The class is the one that the package names, not the first of the file.
        (
            {
                "kind": "outputs",
                "name": "door_output",
                "type": "custom",
                "module": "crew/doors.py",
            },
            "loud",
            "",
        ),
    ],
)
async def test_the_options_of_an_entry(shelf, asked, options, warning):
    crew = shelf.root / "crew"
    crew.mkdir()
    for name, option in (
        ("sided", "limit=1"),
        ("broken", "ratio=1"),
        ("plain", "window=1"),
    ):
        source = f"class {name.title()}:\n    def __init__(self, {option}): ...\n"
        (crew / f"{name}.py").write_text(source)
    told = json.dumps([{"name": "limit", "type": "int", "default": 100}])
    (crew / "sided.schema.json").write_text(told)
    (crew / "broken.schema.json").write_text("not json {")
    (crew / "doors.py").write_text(
        "class In:\n    def __init__(self, bell: str = ''): ...\n"
        "class Out:\n    def __init__(self, loud: bool = False): ...\n"
    )
    (shelf.root / "kohaku.yaml").write_text(
        "name: crew\nio:\n- {name: door_output, module: crew.doors, class: Out}\n"
    )
    answer = await shelf.ask("POST", "/schema", **{"kind": "plugins", **asked})
    assert [param["name"] for param in answer["params"]] == options.split()
    assert [line["code"] for line in answer["warnings"]] == warning.split()


@pytest.mark.parametrize(
    "config, error",
    [
        ({}, None),
        ({"tools": "should-be-list"}, ""),
        ({"tools": [{"type": "builtin", "name": "none"}]}, "unknown_builtin_tool"),
        ({"tools": [{"type": "custom", "name": "x"}]}, "missing_module"),
        (
            {"subagents": [{"type": "builtin", "name": "none"}]},
            "unknown_builtin_subagent",
        ),
        ({"system_prompt_file": "/abs/path.md"}, "absolute_prompt_path"),
    ],
)
async def test_what_is_wrong_with_a_creature(shelf, config, error):
    answer = await shelf.ask("POST", "/validate/creature", config=config)
    assert answer["ok"] == (error is None) == (not answer["errors"])
    if error:
        assert error in [line["code"] for line in answer["errors"]]


async def test_settings_of_a_subagent_that_change_nothing_are_named(shelf):
    entries = [
        "explore",
        {"name": "critic", "options": {"max_turn": 4}},
        {"name": "plan", "interactive": True, "type": "custom", "module": "p"},
    ]
    config = {"name": "x", "subagents": entries}
    answer = await shelf.ask("POST", "/validate/creature", config=config)
    expected = [
        (f"subagents[{i}]", note)
        for i, entry in enumerate(entries)
        for note in unused_settings(parse_subagent_config(entry))
    ]
    assert answer["ok"] and len(expected) == 3
    told = [(line["field"], line["message"]) for line in answer["warnings"]]
    assert told == expected


async def test_what_is_wrong_with_a_module(shelf):
    url = "/validate/module"
    assert (await shelf.ask("POST", url, kind="tools", source="x = 1\n"))["ok"]
    broken = await shelf.ask("POST", url, kind="tools", source="def broken(:\n")
    assert not broken["ok"] and broken["errors"][0]["code"] == "syntax_error"
    await shelf.ask("POST", url, 400, kind="no", source="x = 1")
