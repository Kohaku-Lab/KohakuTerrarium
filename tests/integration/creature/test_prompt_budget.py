"""Budget gate for everything the framework injects into a turn.

One fat workflow: build the reference creature both ways, measure the whole
per-turn payload (system prompt plus native tool schemas), and assert the size
targets alongside the structural invariants that produce them.

The fixture mirrors the shipped ``@kt-biome/creatures/general`` loadout but
carries no package references, so this runs on the CI matrix where kt-biome is
not installed. When that loadout changes, this fixture changes with it.
"""

import json
from pathlib import Path

import pytest

from kohakuterrarium.builtins.plugins.apps.plugin import FULL_PAGE_PART
from kohakuterrarium.builtins.plugins.browser.plugin import (
    PROMPT as BROWSER_PROMPT,
    BrowserPlugin,
)
from kohakuterrarium.builtins.plugins.ui_declarative.reference import (
    inline_ui_section,
)
from kohakuterrarium.builtins.tools.canvas.tool import CanvasTool
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.gate import visible_tool_names
from kohakuterrarium.llm.tools.schemas import _BUILTIN_SCHEMAS
from kohakuterrarium.core.tools.schemas import build_tool_schemas
from kohakuterrarium.prompt.framework_hints import (
    HINT_GROUP_MODEL,
    get_framework_hint,
    team_block,
)
from kohakuterrarium.prompt.presentation import CLOSING, HEADING, OPENING
from kohakuterrarium.testing.llm import ScriptedLLM

FIXTURE = Path(__file__).parents[2] / "fixtures" / "creatures" / "budget_ref"

# Chars, not tokens: char counts are deterministic and need no tokenizer.
# ~4 chars per token, so these are roughly 4k and 16k tokens.
MAX_STANDARD_CHARS = 16_000
MAX_FULL_CHARS = 64_000

MAX_CALLABLES = 20
# One nested-array schema (ask: options + show) legitimately needs
# more than a flat one; the aggregate budget above is the real constraint.
MAX_SCHEMA_CHARS = 1_500
# A list of actions of many kinds, whose fields all stand in one item.
MAX_LIST_SCHEMA_CHARS = 1_700
MAX_TOOL_GUIDANCE_CHARS = 1100
MAX_BROWSER_PROMPT_CHARS = 600
MAX_WIDGET_GUIDANCE_CHARS = 900
# ``## Presenting your answer`` with the inline-UI reference and the app part.
# Components past the common set are named only (``info("ui:<name>")``).
MAX_PRESENTATION_CHARS = 7_000
# The same section when ``info`` is not callable and every component is inline.
MAX_PRESENTATION_INLINE_CHARS = 9_000

# The fixed text about the group; a creature that joins one mid-session reads it
# beside a message, on top of the schemas of the group tools.
MAX_GROUP_CHARS = 900

BACKGROUND_CAPABLE = {"bash", "python", "web_fetch", "web_search"}


@pytest.fixture
def reference_workspace(tmp_path, monkeypatch):
    """Provide an empty user home and working directory for the reference agent."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    return workspace


def _measure(agent, mode):
    """Return (framework_chars, schemas) for one built agent."""
    base = agent.config.system_prompt
    prompt = agent._controller_config.system_prompt
    visible = set(visible_tool_names(agent.registry, agent._visible_catalog()))
    visible |= set(agent.registry.list_subagents())
    schemas = [
        schema
        for schema in build_tool_schemas(agent.registry, tool_doc_mode=mode)
        if schema.name in visible
    ]
    schema_chars = sum(
        len(s.name) + len(s.description) + len(json.dumps(s.parameters))
        for s in schemas
    )
    return (len(prompt) - len(base)) + schema_chars, schemas


class TestPromptBudget:
    @pytest.mark.asyncio
    async def test_framework_payload_stays_within_budget(self, reference_workspace):
        config = load_agent_config(str(FIXTURE))
        assert config.tool_format == "native"
        # kt-biome ships `full`; both modes are measured explicitly below so
        # the gate does not depend on which one is the current default.
        assert config.tool_doc_mode == "full"

        # ── standard: the lean mode ────────────────────────────────────
        config.tool_doc_mode = "standard"
        agent = await Agent.build(
            config,
            llm=ScriptedLLM(["ok"]),
            pwd=str(reference_workspace),
            io="headless",
            strict=False,
        )
        try:
            standard_chars, schemas = _measure(agent, "standard")
            prompt = agent._controller_config.system_prompt

            assert standard_chars <= MAX_STANDARD_CHARS, (
                f"framework payload is {standard_chars} chars "
                f"(~{standard_chars // 4} tok), budget {MAX_STANDARD_CHARS}"
            )

            # Tool selection degrades past roughly twenty callables.
            assert len(schemas) <= MAX_CALLABLES, [s.name for s in schemas]

            # Native providers carry the inventory as schema; the prompt must
            # not repeat it, in prose or as a sub-agent list.
            assert "## Available Functions" not in prompt
            assert "## Available Sub-Agents" not in prompt
            assert "## Skills" not in prompt

            # No call-syntax prose for a format that has none.
            assert "## Calling functions" not in prompt
            assert "## Output format" not in prompt

            # The browser plugin is off by default and costs nothing while off.
            assert not [s.name for s in schemas if s.name.startswith("browser_")]
            assert "browser_" not in prompt and "page_content" not in prompt

            # Its folder is told once, since nothing else in the prompt names it.
            told = f"Working folder: {reference_workspace.as_posix()}."
            assert prompt.count(told) == 1

            # Solo creature: no graph sections at all.
            assert "Working with the group" not in prompt
            assert "## Your team" not in prompt
            assert "Internal Channels" not in prompt

            # Framework semantics stated once, not per schema.
            payload = prompt + json.dumps([s.parameters for s in schemas])
            assert payload.count("context-isolated") == 1
            assert "continue the previous task" in prompt
            # Sub-agents and background-capable tools are both present, so
            # the execution model carries every part.
            assert "start the same way" in prompt
            assert "server, watcher, or daemon" in prompt

            for schema in schemas:
                blob = json.dumps(schema.parameters)
                assert len(blob) <= MAX_SCHEMA_CHARS, f"{schema.name}: {len(blob)}"
                has_bg = "run_in_background" in schema.parameters.get("properties", {})
                is_subagent = schema.name in set(agent.registry.list_subagents())
                if not is_subagent:
                    assert has_bg == (
                        schema.name in BACKGROUND_CAPABLE
                    ), f"{schema.name} background flag is wrong"

            assert any(schema.name == "bash" for schema in schemas)
            assert "what runs in the background holds back no other call" in prompt
            assert "allow_concurrent" not in prompt
            if "## Tool guidance" in prompt:
                section = prompt.split("## Tool guidance", 1)[1].split("\n## ", 1)[0]
                # The line about the folder follows without a heading.
                section = section.split("\nWorking folder: ", 1)[0]
                assert len(section) <= MAX_TOOL_GUIDANCE_CHARS

            # Descriptions are the always-loaded tier and stay capped.
            for schema in schemas:
                assert len(schema.description) <= 160, schema.name
        finally:
            await agent.stop()

        # ``## Presenting your answer`` is the main output vocabulary when a
        # client draws kt.ui and kt.app; with both parts it stays capped.
        section = "\n\n".join(
            [HEADING, OPENING, inline_ui_section(), FULL_PAGE_PART, CLOSING]
        )
        assert len(section) <= MAX_PRESENTATION_CHARS, len(section)
        inline = "\n\n".join(
            [HEADING, OPENING, inline_ui_section(False), FULL_PAGE_PART, CLOSING]
        )
        assert len(inline) <= MAX_PRESENTATION_INLINE_CHARS, len(inline)

        team = team_block(
            privileged=False,
            may_spawn=True,
            limit=16,
            child_limit=8,
            creator="lead",
            has_team=True,
        )
        group = f"{get_framework_hint(HINT_GROUP_MODEL)}\n{team}"
        assert len(group) <= MAX_GROUP_CHARS, len(group)

        # ── full: every usage tier inlined; the shipped default ────────
        config.tool_doc_mode = "full"
        agent = await Agent.build(
            config,
            llm=ScriptedLLM(["ok"]),
            pwd=str(reference_workspace),
            io="headless",
            strict=False,
        )
        try:
            full_chars, _ = _measure(agent, "full")
            prompt = agent._controller_config.system_prompt
            assert full_chars <= MAX_FULL_CHARS, (
                f"full payload is {full_chars} chars "
                f"(~{full_chars // 4} tok), budget {MAX_FULL_CHARS}"
            )
            assert "## Function Documentation" in prompt
            # Reference material never inlines, in any mode.
            assert "## Reference" not in prompt
            assert full_chars > standard_chars
        finally:
            await agent.stop()

        # ── plugin-contributed widget tools: guidance and schema caps ──
        # These tools appear only while a client renders them; when they do,
        # the default host preset is the longest guidance they can carry.
        app_tool = CanvasTool(always_offered=False)
        assert len(app_tool.prompt_contribution()) <= MAX_WIDGET_GUIDANCE_CHARS
        assert len(json.dumps(_BUILTIN_SCHEMAS["canvas"])) <= MAX_SCHEMA_CHARS
        assert len(app_tool.description) <= 160

        # ── the browser plugin's tools and prompt block, when it is on ──
        browser = BrowserPlugin()
        browser_registry = Registry()
        for tool in browser.contribute_tools():
            browser_registry.register_tool(tool)
        browser_schemas = {
            spec.name: spec.parameters for spec in build_tool_schemas(browser_registry)
        }
        for tool in browser.contribute_tools():
            schema = json.dumps(browser_schemas[tool.tool_name])
            most = (
                MAX_LIST_SCHEMA_CHARS
                if tool.tool_name == "browser_act"
                else MAX_SCHEMA_CHARS
            )
            assert len(schema) <= most, (tool.tool_name, len(schema))
            assert len(tool.description) <= 160
            assert tool.prompt_contribution() is None
        assert len(BROWSER_PROMPT) <= MAX_BROWSER_PROMPT_CHARS

    @pytest.mark.asyncio
    async def test_per_tool_full_override_costs_only_that_tool(
        self, reference_workspace
    ):
        # A creature on `standard` can still opt one tool into the usage tier,
        # and pays for that tool alone.
        config = load_agent_config(str(FIXTURE))
        config.tool_doc_mode = "standard"
        for entry in config.tools:
            entry.doc_mode = "full" if entry.name == "multi_edit" else None

        agent = await Agent.build(
            config,
            llm=ScriptedLLM(["ok"]),
            pwd=str(reference_workspace),
            io="headless",
            strict=False,
        )
        try:
            prompt = agent._controller_config.system_prompt
            assert "## Function Documentation" in prompt
            section = prompt.split("## Function Documentation", 1)[1]
            assert "multi_edit" in section
            assert "# grep" not in section
            assert "# bash" not in section
        finally:
            await agent.stop()
