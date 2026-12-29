"""Integration test for :mod:`kohakuterrarium.prompt`.

This file is the comprehensive *usage example* of the ``prompt/`` package
— it drives prompt assembly exactly the way the framework does, never by
poking the aggregator's private helpers.

How the codebase actually uses ``prompt/``:

* ``bootstrap/agent_init._init_controller`` calls
  :func:`prompt.aggregator.aggregate_system_prompt` at *agent
  construction* time to build the controller's system prompt from the
  base ``system.md`` + the auto-generated tool list + framework hints +
  runtime-plugin contributions.
* The controller then loads *on-demand* tool docs when the model emits
  an ``##info <tool>##`` command (``commands/read.InfoCommand`` →
  ``builtin_skills``). Dynamic mode keeps full docs OUT of the system
  prompt; ``info`` pulls them in per request.
* ``prompt.template.render_template`` powers the Jinja-like base-prompt
  rendering and raises :class:`jinja2.TemplateSyntaxError` on bad syntax.

So each test below builds a *real* ``Agent`` from an on-disk config —
``config.yaml`` + ``prompts/system.md`` + declared builtin tools + a
real custom plugin module that contributes a prompt fragment — and then
runs a *real* turn through a ``ScriptedLLM``. The LLM is the only seam.
"""

import asyncio
import textwrap
from dataclasses import replace
from pathlib import Path

import pytest
from jinja2 import TemplateSyntaxError

from kohakuterrarium.builtins.plugins.apps.plugin import (
    FULL_PAGE_PART,
    WITH_INLINE_LINE,
    AppsPlugin,
)
from kohakuterrarium.builtins.plugins.ui_declarative import UiDeclarativePlugin
from kohakuterrarium.builtins.tools.files.read import ReadTool
from kohakuterrarium.builtins.tools.canvas.tool import CanvasTool
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.studio.node.attach.event_stream import StreamOutput
from kohakuterrarium.prompt.presentation import CLOSING as PRESENTING_CLOSING
from kohakuterrarium.prompt.presentation import HEADING as PRESENTING
from kohakuterrarium.prompt.aggregator import aggregate_system_prompt
from kohakuterrarium.prompt.framework_hints import (
    HINT_EXECUTION_MODEL,
    HINT_OUTPUT_MODEL,
    canonical_keys,
    get_framework_hint,
    merge_overrides,
)
from kohakuterrarium.prompt.tool_contributions import (
    build_tool_guidance_section,
    collect_tool_contributions,
)
from kohakuterrarium.prompt.loader import (
    load_prompt,
    load_prompt_with_fallback,
    load_prompts_folder,
)
from kohakuterrarium.prompt.template import (
    PromptTemplate,
    render_template,
    render_template_safe,
)
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.output import OutputRecorder

pytestmark = pytest.mark.timeout(60)


# ---------------------------------------------------------------------------
# On-disk agent config builder
# ---------------------------------------------------------------------------

# A real plugin module dropped into the agent's ``custom/`` folder. It is
# loaded by ``ModuleLoader`` exactly like a user-shipped plugin and its
# ``get_prompt_content`` fragment must land in the assembled system
# prompt (between tool guidance and framework hints).
_PLUGIN_SOURCE = textwrap.dedent('''
    """A real prompt-contributing plugin for the prompt integration test."""

    from kohakuterrarium.modules.plugin.base import BasePlugin


    class BannerPlugin(BasePlugin):
        name = "banner"
        priority = 50

        def get_prompt_content(self, context):
            return "## Banner\\n\\nSAFETY-BANNER: always confirm destructive ops."
    ''').strip()


_SYSTEM_MD = textwrap.dedent("""
    # {{ agent_name }}

    You are Prompttest, a meticulous file-handling assistant.
    PERSONALITY-MARKER: you always read before you write.
    """).strip()


_CONFIG_YAML = textwrap.dedent("""
    name: prompttest
    system_prompt_file: prompts/system.md

    controller:
      llm: ""
      tool_doc_mode: standard
      tool_format: bracket

    tools:
      - { name: read, type: builtin }
      - { name: write, type: builtin }
      - { name: bash, type: builtin }

    plugins:
      - name: banner
        type: custom
        module: custom/banner_plugin.py
        class: BannerPlugin
    """).strip()


def _write_agent(root: Path) -> Path:
    """Materialize a complete on-disk agent config under ``root``."""
    agent_dir = root / "prompttest_agent"
    (agent_dir / "prompts").mkdir(parents=True)
    (agent_dir / "custom").mkdir(parents=True)

    (agent_dir / "config.yaml").write_text(_CONFIG_YAML, encoding="utf-8")
    (agent_dir / "prompts" / "system.md").write_text(_SYSTEM_MD, encoding="utf-8")
    (agent_dir / "custom" / "banner_plugin.py").write_text(
        _PLUGIN_SOURCE, encoding="utf-8"
    )
    return agent_dir


def _patch_llm(monkeypatch: pytest.MonkeyPatch, llm: ScriptedLLM) -> None:
    """Replace both ``create_llm_provider`` import sites with the script.

    ``bootstrap.agent_init`` imports ``create_llm_provider`` by name, so
    patching only ``bootstrap.llm`` would miss it. Patch both.
    """
    monkeypatch.setattr(
        "kohakuterrarium.bootstrap.llm.create_llm_provider",
        lambda *a, **k: llm,
    )
    monkeypatch.setattr(
        "kohakuterrarium.bootstrap.agent_init.create_llm_provider",
        lambda *a, **k: llm,
    )


class _SendMessageTool(BaseTool):
    """A tool named ``send_message`` — the aggregator special-cases this
    name for channel-hint generation and for example synthesis."""

    @property
    def tool_name(self) -> str:
        return "send_message"

    @property
    def description(self) -> str:
        return "Send a message to a named channel. Use it to publish results or updates to the channels listed in your prompt."

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs) -> ToolResult:  # pragma: no cover
        return ToolResult(output="sent")


class _GuidanceTool(BaseTool):
    """A tool that contributes per-tool prompt guidance in the ``first``
    bucket — exercises ``prompt/tool_contributions.py``."""

    prompt_contribution_bucket = "first"

    @property
    def tool_name(self) -> str:
        return "guide"

    @property
    def description(self) -> str:
        return "A tool with prompt guidance."

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def prompt_contribution(self) -> str:
        return "GUIDE-CONTRIBUTION: always call guide before anything else."

    async def _execute(self, args, **kwargs) -> ToolResult:  # pragma: no cover
        return ToolResult(output="guided")


def _conversation_text(agent: Agent) -> str:
    """Flatten the controller conversation into a single searchable string."""
    chunks: list[str] = []
    for msg in agent.controller.conversation.to_messages():
        content = msg.get("content", "")
        if isinstance(content, str):
            chunks.append(content)
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict):
                    chunks.append(str(part.get("text", "")))
    return "\n".join(chunks)


# ---------------------------------------------------------------------------
# Workflows
# ---------------------------------------------------------------------------


class TestPromptIntegration:
    """End-to-end workflows for the ``prompt/`` package."""

    async def test_agent_construction_assembles_system_prompt_then_info_loads_docs(
        self, tmp_path, monkeypatch
    ):
        """The headline workflow.

        Build a real ``Agent`` from an on-disk config whose ``system.md``
        carries a personality marker, that declares three builtin tools,
        and that loads a real custom plugin contributing a prompt
        fragment. Then:

        1. Assert the *assembled* controller system prompt contains —
           - the base personality from ``system.md`` (template-rendered),
           - the auto-generated tool LIST (name + one-line desc per tool),
           - the framework hints (call syntax + ``info`` command),
           - the custom plugin's contribution.
        2. Assert it does NOT embed full tool docs — dynamic mode keeps
           those on-demand.
        3. Run a real turn where the controller emits ``##info read##``
           and assert the full ``read`` tool documentation is pulled into
           the conversation on demand (and was NOT there before).
        """
        agent_dir = _write_agent(tmp_path)

        llm = ScriptedLLM(
            [
                # Turn 1: the model asks for the read tool's full docs.
                ScriptEntry("Let me check the docs. [/info]read[info/]"),
            ]
        )
        _patch_llm(monkeypatch, llm)

        agent = Agent.from_path(
            str(agent_dir), output_module=OutputRecorder(), pwd=str(tmp_path)
        )
        try:
            await agent.start()

            system_prompt = agent.controller.config.system_prompt

            # 1a. Base personality survived template rendering. The
            # ``{{ agent_name }}`` placeholder resolved to the config name.
            assert "PERSONALITY-MARKER: you always read before you write." in (
                system_prompt
            )
            assert "# prompttest" in system_prompt
            assert "{{ agent_name }}" not in system_prompt

            # 1b. Auto-generated tool list: name + one-line description,
            # exactly one line each, sourced from the tool classes.
            assert "## Available Functions" in system_prompt
            assert (
                "- `read`: Read a file: numbered text, images, PDFs, sound, video. Use it to inspect any file, and before write or multi_edit.\n"
                in system_prompt
            )
            assert (
                "- `write`: Create a file or replace its contents; read an existing file first. Use it for new files and full rewrites.\n"
                in system_prompt
            )
            assert (
                "- `bash`: Run a shell command. Use it for builds, tests, git, installs, process control. Not for reading or editing files (cat, sed) - use read."
                in system_prompt
            )

            # 1c. Framework hints: call syntax + the on-demand info command.
            assert "## Calling functions" in system_prompt
            assert "[/function_name" in system_prompt
            assert "[/info]" in system_prompt
            assert "Background work reports once" in system_prompt
            assert "server, watcher, or daemon" in system_prompt
            assert "controller round" not in system_prompt
            # The builtin ``fork`` sub-agent and ``bash`` are both visible.
            assert agent.registry.list_subagents() == ["fork"]
            assert "context-isolated" in system_prompt
            assert "`run_in_background` start the same way" in system_prompt

            # 1e. Turning the only background-capable tool off drops its
            # parts and keeps the sub-agent parts; turning it on restores them.
            before = agent.get_system_prompt()
            agent.set_tool_enabled("bash", False)
            off = agent.get_system_prompt()
            assert "Sub-agents run in the background" in off
            assert "context-isolated" in off
            assert "Tools that accept `run_in_background`" not in off
            assert "server, watcher, or daemon" not in off
            agent.set_tool_enabled("bash", True)
            after = agent.get_system_prompt()
            assert after.split("## Execution model")[1] == (
                before.split("## Execution model")[1]
            )

            # 1d. The custom plugin's contribution is present, and placed
            # after the tool list (runtime plugin prose sits between tool
            # guidance and framework hints).
            assert "SAFETY-BANNER: always confirm destructive ops." in system_prompt
            assert system_prompt.index("## Available Functions") < system_prompt.index(
                "SAFETY-BANNER"
            )

            # 2. Dynamic mode: the multi-section ``read`` doc body is NOT
            # embedded. The static-mode-only header must be absent, and
            # the SAFETY section heading from read.md must not be inlined.
            assert "## Function Documentation" not in system_prompt
            assert "Returns text with the number of each line" not in system_prompt
            assert "## Reference" not in system_prompt

            # 3a. Before the turn, the conversation has only the system
            # message — no read docs anywhere.
            assert "Returns text with the number of each line" not in (
                _conversation_text(agent)
            )

            # 3b. Run the real turn. The controller parses ``##info read##``
            # inline and the InfoCommand pulls the builtin skill body.
            await agent.inject_input("How do I read a file?")

            convo = _conversation_text(agent)
            # The full doc body (not just the one-line description) is now
            # in the conversation, delivered on demand.
            assert "Returns text with the number of each line" in convo
            # ``info`` delivers both tiers in one round-trip, including the
            # reference material no prompt mode inlines.
            assert "## Reference" in convo
            # The model reads the document in the same turn and goes on.
            assert llm.call_count == 2

            # 4. A plugin-contributed tool that needs a renderer: registered
            # with the plugin, but absent from every prompt section until an
            # attached output reports ``kt.app``, and gone again on detach or
            # when the plugin is disabled.
            web = StreamOutput("web", asyncio.Queue(), agent=agent)
            await agent.add_plugin(AppsPlugin(allowed_hosts=["esm.sh"]))
            assert "canvas" in agent.registry.list_tools()
            live = agent.get_system_prompt()
            assert "`canvas`" not in live and "kt.send(name, data)" not in live

            agent.output_router.add_secondary(web)
            assert "`canvas`" not in agent.get_system_prompt(), "no hello yet"
            web.set_client_renderers({"kt.app": 1})
            live = agent.get_system_prompt()
            assert "- `canvas`: Put a page (HTML app), document, code, image" in live
            assert "load only from esm.sh" in live
            guidance = live.index("`kt.send(name, data)`")
            assert live.index("## Available Functions") < guidance
            assert "PERSONALITY-MARKER" in live and "SAFETY-BANNER" in live

            agent.output_router.remove_secondary(web)
            assert "`canvas`" not in agent.get_system_prompt()

            agent.output_router.add_secondary(web)
            assert "`canvas`" in agent.get_system_prompt()

            # 6. ``## Presenting your answer``: right after the base prompt,
            # one part per plugin whose client renders it, gone with the last.
            await agent.add_plugin(UiDeclarativePlugin())
            web.set_client_renderers({"kt.app": 1, "kt.ui": 1})
            live = agent.get_system_prompt()
            section = live.index(PRESENTING)
            assert (
                live.index("PERSONALITY-MARKER") < section < live.index("SAFETY-BANNER")
            )
            assert section < live.index("## Available Functions")
            assert live.index("### Inline components") > section
            assert f"{FULL_PAGE_PART} {WITH_INLINE_LINE}" in live
            assert live.index(PRESENTING_CLOSING) < live.index("## Available Functions")
            web.set_client_renderers({"kt.ui": 1})
            live = agent.get_system_prompt()
            assert PRESENTING in live and "### Inline components" in live
            assert FULL_PAGE_PART not in live and "`canvas`" not in live
            web.set_client_renderers({})
            live = agent.get_system_prompt()
            assert PRESENTING not in live and PRESENTING_CLOSING not in live
            web.set_client_renderers({"kt.app": 1})
            live = agent.get_system_prompt()
            assert FULL_PAGE_PART in live and WITH_INLINE_LINE not in live
            assert "### Inline components" not in live

            agent.plugins.disable("ui.apps")
            assert "canvas" not in agent.registry.list_tools()
            assert "`canvas`" not in agent.get_system_prompt()
            assert PRESENTING not in agent.get_system_prompt()

            # A listed canvas stays without a client that draws pages; how to
            # write a page is said only while one is attached.
            agent.add_tool(CanvasTool())
            web.set_client_renderers({})
            live = agent.get_system_prompt()
            assert "- `canvas`:" in live and "about 400px" not in live
            web.set_client_renderers({"kt.app": 1})
            assert "about 400px" in agent.get_system_prompt()
            agent.output_router.remove_secondary(web)
        finally:
            await agent.stop()

        # 7. Where the tools work is told only when that is another computer.
        config = load_agent_config(str(agent_dir))
        told = {
            place: Agent(
                replace(config, works_at=place), llm=ScriptedLLM([])
            ).get_system_prompt()
            for place in ("", "container:shed:/work", "Shed <mira@shed.example:/work>")
        }
        line = "Your tools work on a container, shed"
        assert line in told["container:shed:/work"]
        assert "Your tools work on" not in told[""]
        # How a page served there is seen; of a named place only the name is told.
        seen = [place for place, prompt in told.items() if "ssh -L" in prompt]
        assert seen == ["Shed <mira@shed.example:/work>"]
        assert "mira@" not in told[seen[0]]

        # ─── Second agent: NATIVE tool_format + framework_hint_overrides ───
        # The aggregator behaves differently for native mode (no bracket
        # syntax examples, API-driven calling) and honours per-creature
        # ``framework_hint_overrides`` — an empty-string override drops a
        # whole block, a prose override replaces it verbatim.
        native_dir = tmp_path / "native_agent"
        (native_dir / "prompts").mkdir(parents=True)
        (native_dir / "config.yaml").write_text(
            textwrap.dedent("""
                name: nativeagent
                system_prompt_file: prompts/system.md
                controller:
                  llm: ""
                  tool_format: native
                framework_hint_overrides:
                  framework.output_model: ""
                  framework.execution_model: "NATIVE-EXEC-OVERRIDE: be terse."
                tools:
                  - { name: read, type: builtin }
                """).strip(),
            encoding="utf-8",
        )
        (native_dir / "prompts" / "system.md").write_text(
            "You are Nativeagent.", encoding="utf-8"
        )

        llm2 = ScriptedLLM([ScriptEntry("ok")])
        _patch_llm(monkeypatch, llm2)
        native_agent = Agent.from_path(
            str(native_dir), output_module=OutputRecorder(), pwd=str(tmp_path)
        )
        try:
            await native_agent.start()
            sp = native_agent.controller.config.system_prompt
            assert "You are Nativeagent." in sp
            # Native providers carry the inventory as schema, so the prompt
            # must not repeat it...
            assert "## Available Functions" not in sp
            # ...and there is no textual calling-syntax header either.
            assert "## Calling functions" not in sp
            assert "[/function_name" not in sp
            # The empty-string output_model override dropped that block.
            assert "## Output format" not in sp
            # The native execution-model override replaced the default prose.
            assert "NATIVE-EXEC-OVERRIDE: be terse." in sp
            assert "Tools are called via the API's native function" not in sp
            assert "## Execution model" not in sp
            # The override is literal prose: part gates never edit it.
            native_agent.set_tool_enabled("read", False)
            assert "NATIVE-EXEC-OVERRIDE: be terse." in native_agent.get_system_prompt()
        finally:
            await native_agent.stop()

    async def test_base_prompt_template_rendering_and_syntax_error(
        self, tmp_path, monkeypatch
    ):
        """Jinja-like template rendering — the success path and the
        documented failure path.

        ``prompt.template`` powers base-prompt rendering. This workflow
        exercises both public entry points end to end:

        * ``render_template`` / ``PromptTemplate`` substitute variables,
          run conditionals and loops, and the rendered text is what an
          agent's ``system.md`` ultimately becomes.
        * A malformed template raises :class:`jinja2.TemplateSyntaxError`
          (the error documented in ``render_template``'s docstring), and
          ``render_template_safe`` swallows it and returns the original.

        Finally it confirms the *agent path* uses the renderer too: a
        ``system.md`` with a ``{% for %}`` loop renders correctly into
        the assembled system prompt.
        """
        # --- success path: variables, conditional, loop ---
        # The shared Jinja env runs with ``trim_blocks=True``, so the
        # newline immediately following a block tag (``{% endif %}``,
        # ``{% endfor %}``) is stripped — the rendered output reflects
        # exactly what the framework's renderer produces.
        rendered = render_template(
            "Hello {{ who }}!{% if vip %} (VIP){% endif %}\n"
            "{% for t in tools %}- {{ t }}\n{% endfor %}",
            who="agent",
            vip=True,
            tools=["read", "write"],
        )
        assert rendered == "Hello agent! (VIP)- read\n- write\n"

        # PromptTemplate compiles once and renders repeatedly.
        compiled = PromptTemplate("{{ greeting }}, {{ name }}.")
        assert compiled.render(greeting="Hi", name="Prompttest") == "Hi, Prompttest."
        assert compiled.source == "{{ greeting }}, {{ name }}."

        # --- failure path: malformed syntax raises TemplateSyntaxError ---
        with pytest.raises(TemplateSyntaxError):
            render_template("{% if missing_endif %}dangling")

        # render_template_safe degrades to the original string instead.
        broken = "{% if missing_endif %}dangling"
        assert render_template_safe(broken) == broken

        # --- {% include %} resolves a raw file path fallback ---
        # PackagePromptLoader first asks the package manifest, then falls
        # back to a literal file path — so an absolute path to a fragment
        # on disk is includable.
        fragment = tmp_path / "fragment.md"
        fragment.write_text("INCLUDED-FRAGMENT: shared safety rules.", "utf-8")
        # trim_blocks=True strips the newline right after the ``%}`` tag.
        included = render_template(
            'Header\n{% include "' + fragment.as_posix() + '" %}\nFooter'
        )
        assert included == ("Header\nINCLUDED-FRAGMENT: shared safety rules.Footer")
        # A missing include degrades through render_template_safe.
        missing_include = '{% include "definitely-not-a-real-fragment" %}'
        assert render_template_safe(missing_include) == missing_include

        # --- prompt loader: load_prompt / folder / fallback ---
        # ``prompt.loader`` is the package's file-loading surface. The
        # config + sub-agent layers read prompt files through it.
        prompts_dir = tmp_path / "loader_prompts"
        prompts_dir.mkdir()
        (prompts_dir / "alpha.md").write_text("ALPHA BODY", "utf-8")
        (prompts_dir / "beta.txt").write_text("BETA BODY", "utf-8")
        (prompts_dir / "ignored.json").write_text("{}", "utf-8")

        assert load_prompt(prompts_dir / "alpha.md") == "ALPHA BODY"
        with pytest.raises(FileNotFoundError):
            load_prompt(prompts_dir / "nope.md")

        folder = load_prompts_folder(prompts_dir)
        # .md and .txt are loaded (keyed by stem); .json is skipped.
        assert folder == {"alpha": "ALPHA BODY", "beta": "BETA BODY"}
        assert load_prompts_folder(tmp_path / "no_such_dir") == {}

        # Fallback: present file wins, missing file degrades to default.
        assert (
            load_prompt_with_fallback(prompts_dir / "alpha.md", "DEFAULT")
            == "ALPHA BODY"
        )
        assert (
            load_prompt_with_fallback(prompts_dir / "gone.md", "DEFAULT") == "DEFAULT"
        )
        assert load_prompt_with_fallback(None, "DEFAULT") == "DEFAULT"

        # --- agent path: a looping system.md renders into the prompt ---
        agent_dir = tmp_path / "loop_agent"
        (agent_dir / "prompts").mkdir(parents=True)
        (agent_dir / "config.yaml").write_text(
            textwrap.dedent("""
                name: loopagent
                system_prompt_file: prompts/system.md
                controller:
                  llm: ""
                  tool_format: bracket
                tools:
                  - { name: read, type: builtin }
                """).strip(),
            encoding="utf-8",
        )
        # ``tools`` is injected by the aggregator from the registry, so a
        # ``{% for t in tools %}`` loop in system.md resolves against the
        # real registered tool list.
        (agent_dir / "prompts" / "system.md").write_text(
            "Agent {{ agent_name }} has:\n"
            "{% for t in tools %}* {{ t.name }}: {{ t.description }}\n{% endfor %}",
            encoding="utf-8",
        )

        llm = ScriptedLLM([ScriptEntry("Done.")])
        _patch_llm(monkeypatch, llm)

        agent = Agent.from_path(
            str(agent_dir), output_module=OutputRecorder(), pwd=str(tmp_path)
        )
        try:
            await agent.start()
            system_prompt = agent.controller.config.system_prompt
            assert "Agent loopagent has:" in system_prompt
            # The loop iterated over the registry-injected ``tools`` list.
            assert (
                "* read: Read a file: numbered text, images, PDFs, sound, video. Use it to inspect any file, and before write or multi_edit. Not for notebooks - use notebook_read."
                in system_prompt
            )
            # A base prompt that placed ``{{ tools }}`` itself suppresses
            # the auto-appended list — but here we used ``{{ t.name }}``,
            # not the literal ``{{ tools }}`` token, so the auto list is
            # still appended.
            assert "## Available Functions" in system_prompt
        finally:
            await agent.stop()

    async def test_a_brief_tool_works_once_its_documentation_was_read(
        self, tmp_path, monkeypatch
    ):
        agent_dir = tmp_path / "brief_agent"
        agent_dir.mkdir()
        (agent_dir / "config.yaml").write_text(
            "name: brief\nsystem_prompt: Read.\ntool_doc_mode: brief\n"
            "tools: [read, info]\n",
            encoding="utf-8",
        )
        (tmp_path / "leaf.txt").write_text("green", encoding="utf-8")
        look = ("read", {"path": "leaf.txt"})
        llm = ScriptedLLM(
            [
                ScriptEntry(calls=[look]),
                ScriptEntry(calls=[("info", {"name": "read"})]),
                ScriptEntry(calls=[look]),
                ScriptEntry("Green."),
            ]
        )
        _patch_llm(monkeypatch, llm)
        agent = Agent.from_path(
            str(agent_dir), output_module=OutputRecorder(), pwd=str(tmp_path)
        )
        try:
            await agent.start()
            assert (await agent.run("Which tea?")).text == "Green."
        finally:
            await agent.stop()
        told = [str(m["content"]) for m in llm.last_messages if m["role"] == "tool"]
        assert "requires reading its documentation" in told[0]
        assert "green" in told[-1]

    async def test_full_doc_mode_embeds_usage_tier_in_prompt(
        self, tmp_path, monkeypatch
    ):
        """``tool_doc_mode: full`` inlines the usage tier; ``standard`` does not.

        Regression guard: ``_init_controller`` once called the aggregator
        without passing the config's mode through, so the setting was silently
        dropped and every prompt came out in the lean mode.
        """
        agent_dir = tmp_path / "static_agent"
        (agent_dir / "prompts").mkdir(parents=True)
        (agent_dir / "config.yaml").write_text(
            textwrap.dedent("""
                name: staticagent
                system_prompt_file: prompts/system.md
                controller:
                  llm: ""
                  tool_doc_mode: full
                  tool_format: bracket
                tools:
                  - { name: read, type: builtin }
                """).strip(),
            encoding="utf-8",
        )
        (agent_dir / "prompts" / "system.md").write_text(
            "You are Staticagent.", encoding="utf-8"
        )

        llm = ScriptedLLM([ScriptEntry("Acknowledged.")])
        _patch_llm(monkeypatch, llm)

        agent = Agent.from_path(
            str(agent_dir), output_module=OutputRecorder(), pwd=str(tmp_path)
        )
        try:
            await agent.start()
            system_prompt = agent.controller.config.system_prompt

            assert "You are Staticagent." in system_prompt
            # Full mode inlines the usage tier verbatim.
            assert "## Function Documentation" in system_prompt
            assert "## Arguments" in system_prompt
            # ...but never the reference tier, in any mode.
            assert "## Reference" not in system_prompt

            # The same registry in standard mode keeps it out entirely.
            lean = aggregate_system_prompt(
                "You are Staticagent.",
                agent.registry,
                tool_doc_mode="standard",
                tool_format="bracket",
            )
            assert "## Function Documentation" not in lean
            assert "## Available Functions" in lean
        finally:
            await agent.stop()

        # ─── aggregate_system_prompt: the branch matrix ───
        # Build a registry that triggers every conditional in the
        # aggregator's helpers: a ``send_message`` tool (channel hints +
        # example), a guidance-contributing tool, and a registered
        # sub-agent (sub-agent list + example).
        rich_reg = Registry()
        rich_reg.register_tool(ReadTool())
        rich_reg.register_tool(_SendMessageTool())
        rich_reg.register_tool(_GuidanceTool())
        rich_reg.register_subagent(
            "explore",
            SubAgentConfig(name="explore", description="Codebase explorer."),
        )

        # tool_contributions: collect + section assembly.
        triples = collect_tool_contributions(rich_reg)
        assert (
            "first",
            "guide",
            "GUIDE-CONTRIBUTION: always call guide " "before anything else.",
        ) in triples
        guidance_section = build_tool_guidance_section(rich_reg)
        assert "## Tool guidance" in guidance_section
        assert "- **guide**: GUIDE-CONTRIBUTION" in guidance_section
        # An empty registry contributes nothing.
        assert build_tool_guidance_section(Registry()) == ""
        assert collect_tool_contributions(None) == []

        rich_prompt = aggregate_system_prompt(
            "RICH BASE.",
            rich_reg,
            tool_doc_mode="standard",
            tool_format="bracket",
            known_outputs={"discord", "tts"},
        )
        # The sub-agent shows up in the function list...
        assert "**Sub-agents:**" in rich_prompt
        assert "- `explore`: Codebase explorer." in rich_prompt
        # ...the per-tool guidance section is spliced in...
        assert "## Tool guidance" in rich_prompt
        assert "GUIDE-CONTRIBUTION" in rich_prompt
        # ...a registered ``send_message`` is NOT evidence of a graph, so no
        # channel prose fires here; the terrarium layer injects live topology...
        assert "## Internal Channels" not in rich_prompt
        assert "Working with the group" not in rich_prompt
        # ...and the named-outputs section lists the two known outputs.
        assert "## Output format" in rich_prompt
        assert "`discord`" in rich_prompt and "`tts`" in rich_prompt

        # XML tool_format routes through the XML example branch.
        xml_prompt = aggregate_system_prompt(
            "XML BASE.", rich_reg, tool_doc_mode="standard", tool_format="xml"
        )
        assert "## Calling functions" in xml_prompt
        assert "<function" in xml_prompt

        # Static mode + the rich registry → full docs section AND the
        # static execution-model hints.
        static_prompt = aggregate_system_prompt(
            "STATIC RICH BASE.", rich_reg, tool_doc_mode="full"
        )
        assert "## Function Documentation" in static_prompt

        # An empty-string ``framework.output_model`` override drops the
        # whole output block; channel hints + tool list still render.
        no_output = aggregate_system_prompt(
            "NO OUTPUT BASE.",
            rich_reg,
            tool_doc_mode="standard",
            tool_format="bracket",
            framework_hint_overrides={"framework.output_model": ""},
        )
        assert "## Output format" not in no_output
        assert "## Available Functions" in no_output

        # ─── framework_hints public surface ───
        # canonical_keys lists exactly the four recognised override keys.
        keys = canonical_keys()
        assert HINT_OUTPUT_MODEL in keys
        assert HINT_EXECUTION_MODEL in keys
        assert len(keys) == 6
        # A non-canonical key resolves to None (caller-side bug signal).
        assert get_framework_hint("framework.not_a_real_key") is None
        # An override for a canonical key wins verbatim, even empty.
        assert (
            get_framework_hint(HINT_OUTPUT_MODEL, {HINT_OUTPUT_MODEL: "CUSTOM-PROSE"})
            == "CUSTOM-PROSE"
        )
        # Unknown keys in the override map are ignored (no crash).
        assert get_framework_hint(
            HINT_OUTPUT_MODEL, {"bogus.key": "x"}
        ) == get_framework_hint(HINT_OUTPUT_MODEL)
        # merge_overrides: creature-level wins over package-level.
        merged = merge_overrides(
            {"framework.output_model": "pkg", "a": "1"},
            {"framework.output_model": "creature"},
        )
        assert merged == {"framework.output_model": "creature", "a": "1"}
        assert merge_overrides(None, None) == {}
