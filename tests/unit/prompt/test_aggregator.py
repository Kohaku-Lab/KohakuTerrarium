"""Which sections a system prompt has: each one only while its subject exists."""

import re

import pytest

from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.gate import enabled_visibility, renderer_visibility
from kohakuterrarium.modules.plugin.base import ToolVisibility
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolConfig,
    ToolResult,
)
from kohakuterrarium.prompt.aggregator import aggregate_system_prompt
from kohakuterrarium.prompt.framework_hints import system_line, team_block
from kohakuterrarium.skills.registry import Skill, SkillRegistry


class _SubAgent:
    description = "Explores the codebase"


def _tool(name, *, doc_mode=None, says=None, bucket="normal", **traits):
    class Tool(BaseTool):
        tool_name = name
        description = f"what {name} does"
        execution_mode = ExecutionMode.DIRECT
        prompt_contribution_bucket = bucket

        def prompt_contribution(self):
            return says

        async def _execute(self, args, **kwargs):
            return ToolResult(output="")

    for trait, value in traits.items():
        setattr(Tool, trait, value)
    return Tool(config=ToolConfig(doc_mode=doc_mode))


def _registry(*tools, subagents=()):
    registry = Registry()
    for tool in tools:
        registry.register_tool(_tool(tool) if isinstance(tool, str) else tool)
    for name in subagents:
        registry.register_subagent(name, _SubAgent())
    return registry


BASH = _tool("bash", supports_background=True)
INVENTORY, DOCS = "Available Functions", "Function Documentation"
GUIDANCE, OFF, SKILLS = "Tool guidance", "Tools turned off", "Skills"
SYNTAX, OUTPUT = "Calling functions", "Output format"
UNTRUSTED, EXECUTION = "Untrusted content", "Execution model"
SECTIONS = {
    INVENTORY,
    DOCS,
    GUIDANCE,
    OFF,
    SKILLS,
    SYNTAX,
    OUTPUT,
    UNTRUSTED,
    EXECUTION,
}


@pytest.mark.parametrize(
    "tools, options, sections",
    [
        ((), {}, [UNTRUSTED]),
        ((), {"tool_format": "bracket"}, [UNTRUSTED, SYNTAX, OUTPUT]),
        (("read",), {}, [EXECUTION, UNTRUSTED]),
        (
            ("read",),
            {"tool_format": "bracket"},
            [EXECUTION, UNTRUSTED, INVENTORY, SYNTAX, OUTPUT],
        ),
        (
            (_tool("read", says="hint"),),
            {"tool_format": "xml"},
            [EXECUTION, UNTRUSTED, INVENTORY, GUIDANCE, SYNTAX, OUTPUT],
        ),
        (
            ("read",),
            {"tool_doc_mode": "full"},
            [EXECUTION, UNTRUSTED, DOCS],
        ),
        (("read", _tool("grep", doc_mode="full")), {}, [EXECUTION, UNTRUSTED, DOCS]),
        (("read",), {"tool_format": "bracket", "include_hints": False}, [INVENTORY]),
        (
            (_tool("read", says="hint"),),
            {"include_tools": False},
            [EXECUTION, UNTRUSTED],
        ),
        (
            ("read",),
            {"visibility": ToolVisibility(allowed_tools=frozenset())},
            [UNTRUSTED],
        ),
    ],
)
def test_the_sections_and_their_order(tools, options, sections):
    prompt = aggregate_system_prompt(
        "I am {{ who }}.", _registry(*tools), extra_context={"who": "kt"}, **options
    )
    assert prompt.startswith("I am kt.")
    headings = re.findall(r"^## (.+)$", prompt, re.M)
    assert [heading for heading in headings if heading in SECTIONS] == sections
    assert "Reference" not in headings, "that part of a document is only for ``info``"


def test_the_inventory_is_not_repeated_where_the_prompt_places_it():
    prompt = aggregate_system_prompt(
        "{{ tools }}", _registry("read"), tool_format="xml"
    )
    assert prompt.count("what read does") == 1 and INVENTORY not in prompt


@pytest.mark.parametrize("own", ["Ask before you buy.", ""])
def test_the_config_of_a_creature_says_how_a_tool_is_used(own):
    registry = _registry(_tool("ask", says="Ask before a merge."), "read")
    registry.get_tool("ask").config.extra["guidance"] = own
    prompt = aggregate_system_prompt("I help.", registry)
    assert "merge" not in prompt and (f"## {GUIDANCE}" in prompt) is bool(own)
    assert own in prompt


def test_a_hidden_callable_is_named_nowhere():
    canvas = _tool(
        "canvas",
        doc_mode="full",
        says="canvas guidance",
        requires_renderers=frozenset({"kt.app"}),
    )
    registry = _registry("read", BASH, canvas, subagents=["explore"])

    def build(visibility, base="base", tool_format="bracket"):
        return aggregate_system_prompt(
            base, registry, tool_format=tool_format, visibility=visibility
        )

    shown = build(renderer_visibility(registry, {"kt.app": 1}))
    assert "- `canvas`: what canvas does" in shown and "canvas guidance" in shown
    assert f"## {DOCS}" in shown and "- `explore`: Explores the codebase" in shown
    for options in ({}, {"base": "{{ tools }}"}, {"tool_format": "native"}):
        assert "canvas" not in build(renderer_visibility(registry, {}), **options)
    # what a plugin hides is not in the examples either
    only_bash = ToolVisibility(
        allowed_tools=frozenset({"bash"}), allowed_subagents=frozenset()
    )
    prompt = build(only_bash)
    assert "[/bash]" in prompt and "`read`" not in prompt
    assert "file.py" not in prompt and "explore" not in prompt.lower()


def test_only_tools_the_user_turned_off_are_told_as_off():
    registry = _registry("read", "search_history")
    registry.set_tool_enabled("ghost", False)

    def build(**options):
        return aggregate_system_prompt(
            "base", registry, visibility=enabled_visibility(registry), **options
        )

    assert f"## {OFF}" not in build()
    registry.set_tool_enabled("search_history", False)
    block = build().split(f"## {OFF}")[1].split("\n## ")[0]
    assert "`search_history`" in block
    assert "`read`" not in block and "ghost" not in block
    assert f"## {OFF}" not in build(include_tools=False)
    registry.set_tool_enabled("search_history", True)
    assert f"## {OFF}" not in build()


RESULTS = "Tool results are delivered after your response ends"
DISPATCH = "Sub-agents run in the background"
ALONE = "Tools that accept `run_in_background` start in the background"
BOTH = "Tools that accept `run_in_background` start the same way"
REPORTS_ONCE = "Background work reports once"
DAEMON = "server, watcher, or daemon"
ISOLATED = "context-isolated"
PARTS = {RESULTS, DISPATCH, ALONE, BOTH, REPORTS_ONCE, DAEMON, ISOLATED}


@pytest.mark.parametrize(
    "tools, subagents, options, told",
    [
        (["read"], [], {}, {RESULTS}),
        (["read"], ["explore"], {}, {RESULTS, DISPATCH, REPORTS_ONCE, ISOLATED}),
        (["read", BASH], [], {}, {RESULTS, ALONE, REPORTS_ONCE, DAEMON}),
        ([BASH], ["explore"], {}, PARTS - {ALONE}),
        ([BASH], ["explore"], {"background_jobs": False}, {RESULTS, ISOLATED}),
        # hidden from the model, or run by the provider: nothing starts here
        (
            ["read", BASH],
            ["explore"],
            {
                "visibility": ToolVisibility(
                    allowed_tools=frozenset({"read"}), allowed_subagents=frozenset()
                )
            },
            {RESULTS},
        ),
        (
            [_tool("web", supports_background=True, is_provider_native=True)],
            [],
            {},
            {RESULTS},
        ),
    ],
)
def test_the_execution_model_tells_only_what_the_creature_can_start(
    tools, subagents, options, told
):
    prompt = aggregate_system_prompt(
        "base", _registry(*tools, subagents=subagents), **options
    )
    assert {part for part in PARTS if part in prompt} == told


def test_an_own_text_replaces_a_block_word_for_word_but_not_its_gate():
    def build(text, *tools):
        return aggregate_system_prompt(
            "base",
            _registry(*tools),
            framework_hint_overrides={"framework.execution_model": text},
        )

    assert "MINE {literal}" in build("MINE {literal}", "read")
    assert RESULTS not in build("MINE {literal}", "read")
    assert "MINE" not in build("MINE {literal}")
    assert build("", "read") == aggregate_system_prompt(
        "base", _registry()
    ), "an empty text leaves the block out"


def test_the_guidance_of_tools_keeps_one_order():
    registry = _registry(
        _tool("zeta", says=" z \n"),
        _tool("last", says="l", bucket="last"),
        _tool("alpha", says="a", bucket="no such bucket"),
        _tool("silent", says=""),
        _tool("first", says="f", bucket="first"),
    )
    prompt = aggregate_system_prompt("base", registry)
    section = prompt.split(f"## {GUIDANCE}\n\n")[1].split("\n\n")[0]
    assert section == "- **first**: f\n- **alpha**: a\n- **zeta**: z\n- **last**: l"


def test_skills_are_listed_while_they_can_be_loaded():
    skills = SkillRegistry()
    skills.add(Skill("deploy", "Deploy the app", "Run the deploy steps."))

    def build(*visible):
        return aggregate_system_prompt(
            "base",
            registry=_registry("skill", "read"),
            skill_registry=skills,
            visibility=ToolVisibility(allowed_tools=frozenset(visible)),
        )

    assert f"## {SKILLS}" in build("skill") and "deploy" in build("skill")
    assert "deploy" not in build("read")


def test_the_working_folder_is_told_where_a_tool_works_in_it():
    files = _registry(_tool("read", path_arguments=("path",)), "info")
    line = "Working folder: C:/work. Relative paths start there."

    def build(base="base", registry=files, **options):
        return aggregate_system_prompt(
            base, registry, working_folder="C:/work", **options
        )

    assert build().endswith(f"{line} {system_line()}")
    assert line not in build("You work in C:/work, always.")
    assert line not in build(registry=_registry("info"))
    assert line not in build(include_hints=False)
    hidden = ToolVisibility(allowed_tools=frozenset({"info"}))
    assert line not in build(visibility=hidden)


SPAWN, OWN = "Give new work to the member", "outside your team"
UP_TO, EACH_CHILD = "Up to 8 creatures", "may have up to 4"
CHILDLESS, ASK = "children cannot spawn", "`maker` created you"
ALL, NOT_YOURS = "every creature and channel of the group", "not yours to change"
TEAM_PARTS = {SPAWN, OWN, UP_TO, EACH_CHILD, CHILDLESS, ASK, ALL, NOT_YOURS}


@pytest.mark.parametrize(
    "facts, told",
    [
        ({}, {OWN, NOT_YOURS, SPAWN, UP_TO, EACH_CHILD}),
        ({"child_limit": 0}, {OWN, NOT_YOURS, SPAWN, UP_TO, CHILDLESS}),
        ({"limit": None, "child_limit": None}, {OWN, NOT_YOURS, SPAWN}),
        ({"may_spawn": False, "limit": 0}, set()),
        ({"may_spawn": False, "limit": 0, "has_team": True}, {OWN, NOT_YOURS}),
        ({"may_spawn": False, "limit": 0, "creator": "maker"}, {ASK}),
        (
            {"privileged": True, "limit": None, "child_limit": 4},
            {ALL, SPAWN, EACH_CHILD},
        ),
    ],
)
def test_a_creature_is_told_what_it_may_do_with_others(facts, told):
    text = team_block(
        **{
            "privileged": False,
            "may_spawn": True,
            "limit": 8,
            "child_limit": 4,
            "creator": None,
            "has_team": False,
            **facts,
        }
    )
    assert {part for part in TEAM_PARTS if part in text} == told
