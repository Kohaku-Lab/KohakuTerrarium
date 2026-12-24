"""Unit tests for ``prompt/aggregator.py`` — the framework prompt contract.

Every framework section is gated. The bugs this file exists to prevent are
*presence* bugs — a block emitted when its subject does not exist — so each
gate is asserted in both directions: present when true, absent when false.
"""

from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.gate import enabled_visibility, renderer_visibility
from kohakuterrarium.modules.plugin.base import ToolVisibility
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolConfig
from kohakuterrarium.modules.tool.base import ToolResult
from kohakuterrarium.prompt.aggregator import (
    aggregate_system_prompt,
    build_context_message,
)
from kohakuterrarium.skills.registry import Skill, SkillRegistry


def _tool(name, desc, *, doc_mode=None, contribution=None):
    """Build a minimal registerable tool with the requested prompt behavior."""

    class _T(BaseTool):
        @property
        def tool_name(self):
            return name

        @property
        def description(self):
            return desc

        @property
        def execution_mode(self):
            return ExecutionMode.DIRECT

        def prompt_contribution(self):
            return contribution

        async def _execute(self, args, **kwargs):
            return ToolResult(output="")

    return _T(config=ToolConfig(doc_mode=doc_mode))


class _SubAgent:
    description = "Explores the codebase"


def _registry(*tools, subagents=()):
    reg = Registry()
    for tool in tools:
        reg.register_tool(tool)
    for name in subagents:
        reg.register_subagent(name, _SubAgent())
    return reg


class TestBasePrompt:
    def test_base_prompt_leads_the_result(self):
        out = aggregate_system_prompt("YOU ARE X.", _registry(_tool("read", "Read")))
        assert out.startswith("YOU ARE X.")

    def test_template_variables_render(self):
        out = aggregate_system_prompt(
            "I am {{ agent_name }}.", None, extra_context={"agent_name": "kt"}
        )
        assert "I am kt." in out

    def test_tools_variable_suppresses_the_generated_inventory(self):
        reg = _registry(_tool("read", "Read a file"))
        out = aggregate_system_prompt("{{ tools }}", reg, tool_format="bracket")
        assert "## Available Functions" not in out


class TestInventoryGate:
    def test_absent_in_native_mode(self):
        # The provider already receives name + description as schema; a second
        # copy in prose is pure duplication.
        reg = _registry(_tool("read", "Read a file"))
        out = aggregate_system_prompt("base", reg, tool_format="native")
        assert "## Available Functions" not in out
        assert "Read a file" not in out

    def test_present_for_text_formats(self):
        reg = _registry(_tool("read", "Read a file"))
        out = aggregate_system_prompt("base", reg, tool_format="bracket")
        assert "## Available Functions" in out
        assert "- `read`: Read a file" in out

    def test_full_docs_in_native_repeat_no_description(self):
        reg = _registry(_tool("read", "Read a file"))
        out = aggregate_system_prompt(
            "base", reg, tool_format="native", tool_doc_mode="full"
        )
        assert "## Function Documentation" in out
        assert "## Available Functions" not in out

    def test_subagents_listed_for_text_formats(self):
        reg = _registry(_tool("read", "Read"), subagents=["explore"])
        out = aggregate_system_prompt("base", reg, tool_format="bracket")
        assert "**Sub-agents:**" in out
        assert "- `explore`: Explores the codebase" in out


class TestInlineDocsGate:
    def test_absent_in_standard_mode(self):
        reg = _registry(_tool("read", "Read"))
        out = aggregate_system_prompt("base", reg, tool_doc_mode="standard")
        assert "## Function Documentation" not in out

    def test_present_for_a_single_tool_opting_in(self):
        reg = _registry(
            _tool("read", "Read"), _tool("multi_edit", "Edit", doc_mode="full")
        )
        out = aggregate_system_prompt("base", reg, tool_doc_mode="standard")
        assert "## Function Documentation" in out
        # Only the opted-in tool's body is inlined.
        assert "multi_edit" in out.split("## Function Documentation")[1]

    def test_creature_wide_full_inlines_every_tool(self):
        reg = _registry(_tool("read", "Read"), _tool("grep", "Search"))
        out = aggregate_system_prompt("base", reg, tool_doc_mode="full")
        section = out.split("## Function Documentation")[1]
        assert "read" in section and "grep" in section

    def test_reference_tier_never_inlined(self):
        # Progressive disclosure: full inlines the usage tier only; reference
        # material stays behind ``info`` in every mode.
        reg = _registry(_tool("read", "Read"))
        out = aggregate_system_prompt("base", reg, tool_doc_mode="full")
        assert "## Reference" not in out


class TestCallSyntaxGate:
    def test_absent_in_native_mode(self):
        # Examples for a syntax the model must not use are worse than none.
        reg = _registry(_tool("read", "Read"))
        out = aggregate_system_prompt("base", reg, tool_format="native")
        assert "## Calling functions" not in out
        assert "[/read]" not in out

    def test_present_for_bracket(self):
        reg = _registry(_tool("read", "Read"), _tool("bash", "Shell"))
        out = aggregate_system_prompt("base", reg, tool_format="bracket")
        assert "## Calling functions" in out
        assert "[/read]" in out

    def test_examples_are_generated_from_the_active_format(self):
        reg = _registry(_tool("read", "Read"))
        bracket = aggregate_system_prompt("base", reg, tool_format="bracket")
        xml = aggregate_system_prompt("base", reg, tool_format="xml")
        assert "[/read]" in bracket and "<read" not in bracket
        assert "<read" in xml and "[/read]" not in xml


class TestOutputModelGate:
    def test_absent_in_native_mode(self):
        out = aggregate_system_prompt("base", _registry(), tool_format="native")
        assert "## Output format" not in out

    def test_present_for_text_formats(self):
        out = aggregate_system_prompt("base", _registry(), tool_format="bracket")
        assert "## Output format" in out

    def test_named_outputs_interpolated(self):
        out = aggregate_system_prompt(
            "base",
            _registry(),
            tool_format="bracket",
            known_outputs={"discord", "tts"},
        )
        assert "`discord`" in out and "`tts`" in out


class TestGraphSectionsAreNotOwnedHere:
    def test_no_channel_prose_for_a_solo_creature(self):
        # ``send_message`` being registered is not evidence of a graph; the
        # terrarium layer injects live topology when one actually exists.
        reg = _registry(_tool("send_message", "Send to a channel"))
        out = aggregate_system_prompt("base", reg, tool_format="native")
        assert "Internal Channels" not in out
        assert "Working with the group" not in out
        assert "## Your team" not in out


class TestAlwaysOnSections:
    def test_untrusted_content_present_by_default(self):
        out = aggregate_system_prompt("base", _registry(), tool_format="native")
        assert "## Untrusted content" in out

    def test_execution_model_present_for_every_format(self):
        for fmt in ("native", "bracket", "xml"):
            out = aggregate_system_prompt(
                "base", _registry(_tool("read", "Read")), tool_format=fmt
            )
            assert "## Execution model" in out

    def test_hints_suppressed_wholesale(self):
        out = aggregate_system_prompt(
            "base", _registry(), tool_format="bracket", include_hints=False
        )
        for heading in (
            "## Execution model",
            "## Untrusted content",
            "## Calling functions",
            "## Output format",
        ):
            assert heading not in out

    def test_tools_suppressed_wholesale(self):
        reg = _registry(_tool("read", "Read", contribution="Use me wisely."))
        out = aggregate_system_prompt(
            "base", reg, tool_format="bracket", include_tools=False
        )
        assert "## Available Functions" not in out
        assert "## Tool guidance" not in out


class TestTurnedOffToolsGate:
    def test_absent_while_every_tool_is_on(self):
        reg = _registry(_tool("read", "Read"), _tool("search_history", "Search"))
        out = aggregate_system_prompt("base", reg, tool_format="native")
        assert "## Tools turned off" not in out

    def test_names_only_the_tools_that_are_off(self):
        reg = _registry(
            _tool("read", "Read"), _tool("search_history", "Search"), _tool("grep", "G")
        )
        reg.set_tool_enabled("search_history", False)
        out = aggregate_system_prompt(
            "base", reg, tool_format="native", visibility=enabled_visibility(reg)
        )
        block = out.split("## Tools turned off", 1)[1].split("\n## ", 1)[0]
        assert "`search_history`" in block
        assert "`read`" not in block and "`grep`" not in block
        assert "/module enable" in block

    def test_gone_again_once_the_tool_is_back_on(self):
        reg = _registry(_tool("search_history", "Search"))
        reg.set_tool_enabled("search_history", False)
        reg.set_tool_enabled("search_history", True)
        out = aggregate_system_prompt("base", reg, tool_format="native")
        assert "## Tools turned off" not in out

    def test_a_turned_off_name_that_is_not_registered_is_not_listed(self):
        reg = _registry(_tool("read", "Read"))
        reg.set_tool_enabled("ghost", False)
        out = aggregate_system_prompt("base", reg, tool_format="native")
        assert "## Tools turned off" not in out

    def test_absent_when_tools_are_left_out_of_the_prompt(self):
        reg = _registry(_tool("search_history", "Search"))
        reg.set_tool_enabled("search_history", False)
        out = aggregate_system_prompt(
            "base", reg, tool_format="native", include_tools=False
        )
        assert "## Tools turned off" not in out


def _background_tool(name, desc):
    """A tool that declares ``supports_background``."""
    tool = _tool(name, desc)
    type(tool).supports_background = True
    return tool


RESULTS = "Tool results are delivered after your response ends"
SUBAGENT_DISPATCH = "Sub-agents run in the background by default"
TOOL_BACKGROUND_SOLO = "Tools that accept `run_in_background` start in the background"
TOOL_BACKGROUND_WITH_SUBAGENTS = (
    "Tools that accept `run_in_background` start the same way."
)
BACKGROUND_WORK = "Background work reports once"
DAEMON = "server, watcher, or daemon"
ISOLATION = "Sub-agent calls are context-isolated"
NATIVE_DISCIPLINE = "Call only the tools available to you."


def _execution_model(out):
    """The ``## Execution model`` section of ``out``, or ``""`` when absent."""
    if "## Execution model" not in out:
        return ""
    return out.split("## Execution model", 1)[1].split("\n## ", 1)[0]


class TestExecutionModelGate:
    """Each part of ``## Execution model`` exists only while its subject does."""

    def test_absent_without_any_callable(self):
        for registry in (None, _registry()):
            for fmt in ("native", "bracket"):
                out = aggregate_system_prompt("base", registry, tool_format=fmt)
                assert "## Execution model" not in out
                assert "run_in_background" not in out
                assert "Sub-agent" not in out

    def test_plain_tools_get_only_the_always_true_lines(self):
        out = aggregate_system_prompt("base", _registry(_tool("read", "Read")))
        section = _execution_model(out)
        assert RESULTS in section and NATIVE_DISCIPLINE in section
        for absent in (SUBAGENT_DISPATCH, BACKGROUND_WORK, DAEMON, ISOLATION):
            assert absent not in out
        assert "run_in_background" not in out

    def test_subagents_only(self):
        reg = _registry(_tool("read", "Read"), subagents=["explore"])
        section = _execution_model(aggregate_system_prompt("base", reg))
        for present in (RESULTS, SUBAGENT_DISPATCH, BACKGROUND_WORK, ISOLATION):
            assert present in section
        assert "continue the previous task" in section
        assert "Tools that accept" not in section
        assert DAEMON not in section

    def test_background_tool_only(self):
        reg = _registry(_tool("read", "Read"), _background_tool("bash", "Shell"))
        section = _execution_model(aggregate_system_prompt("base", reg))
        for present in (RESULTS, TOOL_BACKGROUND_SOLO, BACKGROUND_WORK, DAEMON):
            assert present in section
        assert "start the same way" not in section
        assert SUBAGENT_DISPATCH not in section and ISOLATION not in section

    def test_background_jobs_off_says_nothing_about_background_work(self):
        reg = _registry(_background_tool("bash", "Shell"), subagents=["explore"])
        on = _execution_model(aggregate_system_prompt("base", reg))
        off = _execution_model(
            aggregate_system_prompt("base", reg, background_jobs=False)
        )
        for part in (SUBAGENT_DISPATCH, BACKGROUND_WORK, DAEMON):
            assert part in on and part not in off
        assert "run_in_background" in on and "run_in_background" not in off
        for kept in (RESULTS, ISOLATION, NATIVE_DISCIPLINE):
            assert kept in off

    def test_both_render_the_canonical_block(self):
        reg = _registry(_background_tool("bash", "Shell"), subagents=["explore"])
        section = _execution_model(aggregate_system_prompt("base", reg))
        for present in (
            RESULTS,
            SUBAGENT_DISPATCH,
            TOOL_BACKGROUND_WITH_SUBAGENTS,
            BACKGROUND_WORK,
            DAEMON,
            ISOLATION,
            NATIVE_DISCIPLINE,
        ):
            assert present in section
        order = [
            section.index(part)
            for part in (RESULTS, SUBAGENT_DISPATCH, BACKGROUND_WORK, ISOLATION)
        ]
        assert order == sorted(order)

    def test_text_formats_close_with_their_call_discipline(self):
        reg = _registry(_tool("read", "Read"))
        section = _execution_model(
            aggregate_system_prompt("base", reg, tool_format="bracket")
        )
        assert "function-call block and nothing else" in section
        assert NATIVE_DISCIPLINE not in section

    def test_hidden_background_tool_drops_its_parts(self):
        reg = _registry(_tool("read", "Read"), _background_tool("bash", "Shell"))
        out = aggregate_system_prompt(
            "base", reg, visibility=ToolVisibility(allowed_tools=frozenset({"read"}))
        )
        assert RESULTS in out
        assert "run_in_background" not in out
        assert BACKGROUND_WORK not in out and DAEMON not in out

    def test_hidden_subagent_drops_its_parts(self):
        reg = _registry(_tool("read", "Read"), subagents=["explore"])
        out = aggregate_system_prompt(
            "base", reg, visibility=ToolVisibility(allowed_subagents=frozenset())
        )
        assert RESULTS in out
        assert SUBAGENT_DISPATCH not in out and ISOLATION not in out
        assert BACKGROUND_WORK not in out

    def test_turned_off_background_tool_drops_its_parts(self):
        reg = _registry(_tool("read", "Read"), _background_tool("bash", "Shell"))
        reg.set_tool_enabled("bash", False)
        off = aggregate_system_prompt("base", reg, visibility=enabled_visibility(reg))
        assert RESULTS in off and BACKGROUND_WORK not in off
        reg.set_tool_enabled("bash", True)
        on = aggregate_system_prompt("base", reg, visibility=enabled_visibility(reg))
        assert BACKGROUND_WORK in on

    def test_only_hidden_callables_means_no_section(self):
        reg = _registry(_background_tool("bash", "Shell"), subagents=["explore"])
        out = aggregate_system_prompt(
            "base",
            reg,
            visibility=ToolVisibility(
                allowed_tools=frozenset(), allowed_subagents=frozenset()
            ),
        )
        assert "## Execution model" not in out

    def test_provider_native_background_tool_is_not_background_capable(self):
        tool = _background_tool("web_search", "Search")
        type(tool).is_provider_native = True
        out = aggregate_system_prompt("base", _registry(tool))
        assert RESULTS in out and "run_in_background" not in out


class TestExecutionModelOverride:
    """An override replaces the block's content; the section gate still applies."""

    OVERRIDE = {"framework.execution_model": "MY-EXEC {literal} prose"}

    def test_override_is_emitted_verbatim_when_a_callable_exists(self):
        reg = _registry(_tool("read", "Read"))
        out = aggregate_system_prompt(
            "base", reg, framework_hint_overrides=self.OVERRIDE
        )
        assert "MY-EXEC {literal} prose" in out
        assert RESULTS not in out and "## Execution model" not in out

    def test_override_is_not_split_by_part_gates(self):
        override = {"framework.execution_model": "Sub-agents and run_in_background."}
        out = aggregate_system_prompt(
            "base", _registry(_tool("read", "Read")), framework_hint_overrides=override
        )
        assert "Sub-agents and run_in_background." in out

    def test_override_is_absent_without_any_callable(self):
        for registry in (None, _registry()):
            out = aggregate_system_prompt(
                "base", registry, framework_hint_overrides=self.OVERRIDE
            )
            assert "MY-EXEC" not in out

    def test_empty_override_omits_the_section(self):
        reg = _registry(_background_tool("bash", "Shell"), subagents=["explore"])
        out = aggregate_system_prompt(
            "base", reg, framework_hint_overrides={"framework.execution_model": ""}
        )
        assert "## Execution model" not in out and RESULTS not in out


class TestToolGuidance:
    def test_contribution_rendered_when_present(self):
        reg = _registry(_tool("ask_user", "Ask", contribution="Waits for a reply."))
        out = aggregate_system_prompt("base", reg)
        assert "## Tool guidance" in out
        assert "Waits for a reply." in out

    def test_section_absent_when_no_tool_contributes(self):
        out = aggregate_system_prompt("base", _registry(_tool("read", "Read")))
        assert "## Tool guidance" not in out


class TestSkillIndexGate:
    def _skills(self):
        skills = SkillRegistry()
        skills.add(Skill("deploy", "Deploy the app", "Run the deploy steps."))
        return skills

    def test_present_while_the_skill_tool_is_visible(self):
        reg = _registry(_tool("skill", "Load a skill."))
        out = aggregate_system_prompt(
            "Base.", registry=reg, skill_registry=self._skills()
        )
        assert "## Skills" in out and "deploy" in out
        assert "Call `skill` directly" in out
        assert "Run `info` for the full body" not in out

    def test_absent_while_the_skill_tool_is_hidden(self):
        reg = _registry(_tool("skill", "Load a skill."), _tool("read", "Read."))
        out = aggregate_system_prompt(
            "Base.",
            registry=reg,
            skill_registry=self._skills(),
            visibility=ToolVisibility(allowed_tools=frozenset({"read"})),
        )
        assert "## Skills" not in out


class TestSectionOrder:
    def test_stable_order_keeps_the_cache_prefix_intact(self):
        reg = _registry(
            _tool("read", "Read", contribution="Read first."), subagents=["explore"]
        )
        out = aggregate_system_prompt("BASE.", reg, tool_format="bracket")
        order = [
            out.index("BASE."),
            out.index("## Available Functions"),
            out.index("## Tool guidance"),
            out.index("## Untrusted content"),
            out.index("## Calling functions"),
            out.index("## Output format"),
            out.index("## Execution model"),
        ]
        assert order == sorted(order)

    def test_repeated_builds_are_byte_identical(self):
        reg = _registry(_tool("read", "Read"), _tool("grep", "Search"))
        first = aggregate_system_prompt("base", reg)
        assert first == aggregate_system_prompt("base", reg)


class TestBuildContextMessage:
    def test_events_only(self):
        assert build_context_message("EVENTS") == "EVENTS"

    def test_job_status_leads(self):
        out = build_context_message("EVENTS", job_status="job-1 running")
        assert out.index("## Running Jobs") < out.index("EVENTS")


def _gated_tool(name, desc, renderers, *, doc_mode=None, contribution=None):
    """A tool the model may see only while ``renderers`` are attached."""
    tool = _tool(name, desc, doc_mode=doc_mode, contribution=contribution)
    type(tool).requires_renderers = frozenset(renderers)
    return tool


class TestCatalogVisibility:
    """A tool hidden from the catalog is absent from every section naming tools."""

    def _reg(self):
        return _registry(
            _tool("read", "Read files", contribution="read guidance"),
            _gated_tool(
                "canvas",
                "Show an app",
                {"kt.app"},
                doc_mode="full",
                contribution="app guidance",
            ),
            subagents=("explore",),
        )

    def _build(self, reg, renderers, base="base", **kwargs):
        return aggregate_system_prompt(
            base,
            reg,
            tool_format="bracket",
            visibility=renderer_visibility(reg, renderers),
            **kwargs,
        )

    def test_gated_tool_absent_without_its_renderer(self):
        out = self._build(self._reg(), {})
        assert "- `read`: Read files" in out
        assert "canvas" not in out
        assert "read guidance" in out and "app guidance" not in out
        assert "## Function Documentation" not in out

    def test_gated_tool_present_with_its_renderer(self):
        out = self._build(self._reg(), {"kt.app": 1})
        assert "- `canvas`: Show an app" in out
        assert "canvas" in out.split("## Function Documentation", 1)[1]
        assert "app guidance" in out

    def test_tools_template_variable_follows_the_gate(self):
        hidden = self._build(self._reg(), {}, base="{{ tools }}")
        shown = self._build(self._reg(), {"kt.app": 1}, base="{{ tools }}")
        assert "canvas" not in hidden and "read" in hidden
        assert "canvas" in shown

    def test_native_guidance_follows_the_gate(self):
        reg = self._reg()
        hidden = aggregate_system_prompt(
            "base", reg, visibility=renderer_visibility(reg, {})
        )
        shown = aggregate_system_prompt(
            "base", reg, visibility=renderer_visibility(reg, {"kt.app": 1})
        )
        assert "app guidance" not in hidden and "app guidance" in shown

    def test_working_folder_is_told_where_a_tool_works_in_it(self):
        read = _tool("read", "Read")
        read.path_arguments = ("path",)
        reg = _registry(read, _tool("info", "Info"))
        line = "Working folder: C:/work. Relative paths start there."

        def prompt(base="base", registry=reg, **kwargs):
            return aggregate_system_prompt(
                base, registry, working_folder="C:/work", **kwargs
            )

        assert prompt().endswith(line)
        assert line not in prompt("You work in C:/work, always.")
        assert line not in prompt(registry=_registry(_tool("info", "Info")))
        assert line not in prompt(include_hints=False)
        hidden = ToolVisibility(allowed_tools=frozenset({"info"}))
        assert line not in prompt(visibility=hidden)

    def test_plugin_visibility_applies_to_text_format_prompts(self):
        visibility = ToolVisibility(
            allowed_tools=frozenset({"canvas"}), allowed_subagents=frozenset()
        )
        out = aggregate_system_prompt(
            "base", self._reg(), tool_format="bracket", visibility=visibility
        )
        listing = out.split("## Available Functions", 1)[1]
        assert "`canvas`" in listing
        assert "Read files" not in listing and "`explore`" not in listing
        assert "read guidance" not in out

    def test_hidden_tools_never_appear_in_call_examples(self):
        reg = _registry(_tool("read", "Read"), _tool("bash", "Shell"))
        visibility = ToolVisibility(allowed_tools=frozenset({"bash"}))
        out = aggregate_system_prompt(
            "base", reg, tool_format="bracket", visibility=visibility
        )
        assert "file.py" not in out and "ls -la" in out
