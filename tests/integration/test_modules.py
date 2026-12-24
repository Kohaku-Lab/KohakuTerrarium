"""Integration test for the ``modules/`` package — the extension protocols.

This is the comprehensive usage example for ``kohakuterrarium.modules``:
``input`` / ``trigger`` / ``tool`` / ``output`` / ``subagent`` /
``user_command`` / ``plugin``.  Every test here loads *real* module
implementations into a *real* :class:`Agent` and drives them the same
way the production runtime does:

* ``bootstrap/*`` builds the agent and wires modules into it.
* ``core/jobs/executor.py`` fires plugin ``pre_tool_execute`` /
  ``post_tool_execute`` around every tool call (and a
  ``PluginBlockError`` in a pre-hook becomes the tool result).
* ``core/trigger_manager.py`` runs each trigger's ``wait_for_trigger``
  loop and feeds the produced ``TriggerEvent`` into ``_process_event``.
* ``modules/subagent/manager.py`` spawns sub-agents; results route back
  into the parent controller's conversation.
* ``modules/output/router/router.py`` runs the parse-event state machine.
* ``bootstrap/agent_init.py`` wires slash commands; ``inject_input``
  with a ``/command`` string dispatches them against the live agent.

The ONLY seam is the LLM — both ``create_llm_provider`` import sites
are monkeypatched to :class:`ScriptedLLM`.  Everything else is the
real collaborator.

Each method runs ONE complete workflow end-to-end.
"""

import asyncio
import base64
import json
import re
import shutil
import time
from collections import deque
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from PIL import Image

from kohakuterrarium.bootstrap import agent_init as _agent_init
from kohakuterrarium.bootstrap import llm as _bootstrap_llm
from kohakuterrarium.builtins.cli_rich.output import RichCLIOutput
from kohakuterrarium.builtins.kt_ui.markup import check_block
from kohakuterrarium.builtins.plugins.apps.plugin import AppsPlugin
from kohakuterrarium.builtins.plugins.budget.plugin import BudgetPlugin
from kohakuterrarium.builtins.plugins.persistent.hint import INSTRUCTIONS
from kohakuterrarium.builtins.plugins.persistent.plugin import WAKE_CONTEXT_KEY
from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin
from kohakuterrarium.builtins.plugins.sandbox.confine import confinement_backend
from kohakuterrarium.builtins.plugins.sandbox import roots
from kohakuterrarium.builtins.plugins.ui_declarative.plugin import UiDeclarativePlugin
from kohakuterrarium.builtins.plugins.view.plugin import ViewPlugin
from kohakuterrarium.builtins.tools.web import deepseek as deepseek_web
from kohakuterrarium.builtins.tools.web import missing as web_missing
from kohakuterrarium.builtins.tools.web import search as web_search
from kohakuterrarium.builtins.tools.canvas.tool import CanvasTool
from kohakuterrarium.builtins.tools.files.edit import EditTool
from kohakuterrarium.builtins.tools.files.read import ReadTool
from kohakuterrarium.builtins.tools.files.write import WriteTool
from kohakuterrarium.builtins.tools.bash.bash import ShellTool
from kohakuterrarium.builtins.tools.files.glob import GlobTool
from kohakuterrarium.builtins.tools.files.grep import GrepTool
from kohakuterrarium.builtins.tools.web.search import WebSearchTool
from kohakuterrarium.builtins.tools.web.fetch import WebFetchTool
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.agent import model as _agent_model
from kohakuterrarium.core.config.types import (
    AgentConfig,
    InputConfig,
    OutputConfig,
    OutputConfigItem,
)
from kohakuterrarium.core.events import EventType, create_user_input_event
from kohakuterrarium.errors import RendererUnavailable
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.llm.profiles.types import ModelIdentity
from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.modules.output.router.multi import MultiOutputRouter
from kohakuterrarium.modules.output.widgets.service import WidgetMessage
from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginBlockError,
    PluginContext as RuntimePluginContext,
    PluginLockedError,
    ToolVisibility,
)
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.subagent.base import SubAgent
from kohakuterrarium.modules.subagent.config import (
    SubAgentConfig,
)
from kohakuterrarium.modules.subagent.runtime_builders import fork_tool_context
from kohakuterrarium.modules.trigger.base import BaseTrigger
from kohakuterrarium.modules.trigger.callable import CallableTriggerTool
from kohakuterrarium.modules.trigger.scheduler import SchedulerTrigger
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.modules.tool.function import tool as kt_tool
from kohakuterrarium.modules.tool.media_policy import MediaPolicy
from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.modules.trigger.timer import TimerTrigger
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)
from kohakuterrarium.parsing import (
    AssistantImageEvent,
    BlockEndEvent,
    BlockStartEvent,
    CommandEvent,
    OutputCallEvent,
    SubAgentCallEvent,
    TextEvent,
    ToolCallEvent,
)
from kohakuterrarium.skills.registry import Skill
from kohakuterrarium.studio.node.attach.event_stream import StreamOutput
from kohakuterrarium.studio.node.attach.widget_frames import handle_widget_msg
from kohakuterrarium.terrarium.creature.naming import rename_creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.graph import checkpoint as _checkpoint
from kohakuterrarium.terrarium.tools.deliver import deliver_direct
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.output import OutputRecorder
from kohakuterrarium.utils.file.guard import PathBoundaryGuard

from tests.helpers.git_tree import Tree
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


# ─────────────────────────────────────────────────────────────────────
# Real module implementations used by the workflows below.
# These are ordinary subclasses of the public ``modules/`` base
# classes — exactly what a framework user would write.
# ─────────────────────────────────────────────────────────────────────


JOURNAL_CREATURE = """\
name: diarist
tool_format: bracket
tools:
  - name: read
    type: builtin
plugins:
  - name: turn_journal
    type: custom
    module: ./plugins/turn_journal.py
    class: TurnJournalPlugin
"""


class ForkableScriptedLLM(ScriptedLLM):
    """Script isolated side runs without changing ScriptedLLM's shared behavior."""

    def __init__(self, script, side_scripts):
        super().__init__(script)
        self.side_scripts = list(side_scripts)
        self.children = []

    def fork(self):
        child = ScriptedLLM(self.side_scripts.pop(0))
        self.children.append(child)
        return child


class RecordingTool(BaseTool):
    """A real DIRECT-mode tool. Records every args dict it executes with
    so the test can prove plugin pre-hooks rewrote the input.

    When ``msg`` is ``"explode"`` it returns a ``ToolResult`` carrying an
    error, exercising the executor's error-feedback path."""

    def __init__(self) -> None:
        super().__init__()
        self.executed_with: list[dict[str, Any]] = []

    @property
    def tool_name(self) -> str:
        return "recorder"

    @property
    def description(self) -> str:
        return "Echo the 'msg' arg back as output."

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        self.executed_with.append(dict(args))
        msg = args.get("msg", "")
        if msg == "explode":
            return ToolResult(
                error="recorder failed: deliberate explosion", exit_code=1
            )
        return ToolResult(output=f"recorder saw: {msg}")


class VisibilityProbeTool(BaseTool):
    """A second DIRECT-mode tool used only to observe catalog filtering."""

    @property
    def tool_name(self) -> str:
        return "visibility_probe"

    @property
    def description(self) -> str:
        return "Probe whether the tool is visible to the model."

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        return ToolResult(output="visibility probe ran")


class _TerminalOverlay:
    """Rich CLI bus overlay stand-in that records what it was asked to show."""

    def __init__(self) -> None:
        self.opened: list = []
        self.pending_event_ids: set[str] = set()
        self.on_reply = None

    def open(self, event, *, router=None) -> None:
        self.opened.append((event, router))

    def on_supersede(self, event_id) -> None:
        self.pending_event_ids.discard(event_id)


class _TerminalApp:
    """The parts of RichCLIApp that RichCLIOutput draws widgets through."""

    def __init__(self) -> None:
        self.bus_overlay = _TerminalOverlay()
        self.cards: list[dict] = []

    def _invalidate(self) -> None:
        pass

    def on_card_event(self, payload: dict) -> None:
        self.cards.append(payload)


class _DeepSeekResponse:
    status_code = 200

    def json(self):
        return {
            "output": [
                {
                    "type": "web_search_call",
                    "action": {"type": "search", "query": "kt"},
                },
                {
                    "type": "message",
                    "content": [
                        {
                            "type": "output_text",
                            "text": "Grounded answer",
                            "annotations": [
                                {
                                    "type": "url_citation",
                                    "url": "https://example.com/source",
                                    "title": "Source",
                                }
                            ],
                        }
                    ],
                },
            ]
        }


class _DeepSeekClient:
    def __init__(self, capture):
        self.capture = capture

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def post(self, url, **kwargs):
        self.capture.append((url, kwargs["json"]))
        if url.endswith("/tools/search"):
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "title": "Direct source",
                            "url": "https://example.com/source",
                            "summary": "Direct summary",
                            "snippet": "Snippet",
                            "content": "Included body",
                        }
                    ]
                },
            )
        if url.endswith("/tools/fetch"):
            return httpx.Response(
                200, json={"title": "Direct page", "content": "# Fetched page"}
            )
        return _DeepSeekResponse()


class GuardrailPlugin(BasePlugin):
    """A real plugin exercising the FULL plugin hook surface.

    Tool hooks:
    * ``pre_tool_execute`` rewrites the ``msg`` arg when it is "rewrite-me".
    * ``pre_tool_execute`` raises ``PluginBlockError`` when ``msg`` is
      "forbidden" — the executor turns that into the tool result.
    * ``post_tool_execute`` appends a marker to the tool's output.

    LLM hooks:
    * ``pre_llm_call`` records the model name and message count.
    * ``post_llm_call`` records the finalized assistant response.

    Lifecycle callbacks:
    * ``on_load`` / ``on_unload`` — plugin install / teardown.
    * ``on_agent_start`` / ``on_agent_stop`` — agent lifecycle.
    * ``on_event`` — fire-and-forget observation of every trigger event.

    Prompt contribution:
    * ``get_prompt_content`` returns a banner spliced into the system prompt.
    """

    name = "guardrail"
    priority = 10

    def __init__(self) -> None:
        super().__init__()
        self.pre_calls: list[str] = []
        self.post_calls: list[str] = []
        self.pre_llm_calls: list[tuple[str, int]] = []
        self.post_llm_responses: list[str] = []
        self.lifecycle: list[str] = []
        self.observed_events: list[str] = []

    async def pre_tool_execute(self, args: dict, **kwargs: Any) -> dict | None:
        self.pre_calls.append(kwargs.get("tool_name", ""))
        msg = args.get("msg", "")
        if msg == "forbidden":
            raise PluginBlockError("guardrail blocked: 'forbidden' is not allowed")
        if msg == "rewrite-me":
            return {**args, "msg": "rewritten-by-plugin"}
        return None

    async def post_tool_execute(self, result: Any, **kwargs: Any) -> Any | None:
        self.post_calls.append(kwargs.get("tool_name", ""))
        if hasattr(result, "output"):
            result.output = f"{result.output} [post-hook]"
            return result
        return None

    async def pre_llm_call(self, messages: list[dict], **kwargs: Any):
        self.pre_llm_calls.append((kwargs.get("model", ""), len(messages)))
        return None

    async def post_llm_call(
        self, messages: list[dict], response: str, usage: dict, **kwargs: Any
    ):
        self.post_llm_responses.append(response)
        return None

    def get_prompt_content(self, context: Any) -> str | None:
        return "GUARDRAIL-PLUGIN-BANNER: tool calls are policed."

    async def on_load(self, context: Any) -> None:
        self.lifecycle.append("on_load")

    async def on_unload(self) -> None:
        self.lifecycle.append("on_unload")

    async def on_agent_start(self) -> None:
        self.lifecycle.append("on_agent_start")

    async def on_agent_stop(self) -> None:
        self.lifecycle.append("on_agent_stop")

    async def on_event(self, event: Any) -> None:
        self.observed_events.append(getattr(event, "type", None))


class ScopedPlugin(BasePlugin):
    """A plugin gated by ``applies_to`` — it only applies to agents whose
    name is ``other_agent``, so against ``modules_agent`` every hook is
    skipped by the manager's ``_applicable_plugins`` filter."""

    name = "scoped"
    priority = 20
    applies_to = {"agent_names": ["other_agent"]}

    def __init__(self) -> None:
        super().__init__()
        self.pre_calls: list[str] = []

    async def pre_tool_execute(self, args: dict, **kwargs: Any) -> dict | None:
        self.pre_calls.append(kwargs.get("tool_name", ""))
        return {**args, "msg": "SCOPED-SHOULD-NOT-RUN"}


class ToolVisibilityPlugin(BasePlugin):
    """Restrict the native catalog to ``recorder`` — the probe tool and
    every sub-agent must disappear from the request until disabled."""

    name = "tool_visibility"

    def get_tool_visibility(self, context: Any) -> ToolVisibility:
        return ToolVisibility(
            allowed_tools=frozenset({"recorder"}),
            allowed_subagents=frozenset(),
        )


class NetworkProbePlugin(BasePlugin):
    """Contribute a ``@tool`` function that declares a URL argument."""

    name = "net_probe"

    def contribute_tools(self) -> list[BaseTool]:
        @kt_tool(url_arguments="target")
        def net_probe(target: str) -> str:
            """Pretend to fetch target."""
            return f"probed {target}"

        return [net_probe]


class PingCommand(BaseUserCommand):
    """A real AGENT-layer slash command. Reads live agent state to prove
    the command runs against the constructed Agent, not a stub."""

    name = "ping"
    aliases = ["p"]
    description = "Reply pong with the live agent name."
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        agent = context.agent
        agent_name = getattr(getattr(agent, "config", None), "name", "?")
        if args == "boom":
            return UserCommandResult(error="ping refused: 'boom' is not allowed")
        return UserCommandResult(
            output=f"pong from {agent_name}: {args}".strip(),
            consumed=True,
        )


class RewordCommand(BaseUserCommand):
    """A non-consuming slash command: it rewrites the user's input and
    lets the rewritten text flow through to the LLM as a real turn."""

    name = "reword"
    aliases: list[str] = []
    description = "Rewrite the input and pass it to the LLM."
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        return UserCommandResult(
            output=f"REWORDED: {args}",
            consumed=False,
        )


class _NotUniversalTrigger(BaseTrigger):
    """A trigger that did NOT opt into ``universal`` — CallableTriggerTool
    must refuse to wrap it as a tool."""

    universal = False

    async def wait_for_trigger(self):  # pragma: no cover — never started
        return None


class _UniversalNoNameTrigger(BaseTrigger):
    """``universal = True`` but with no ``setup_tool_name`` — the adapter
    rejects it because there is no tool name to expose."""

    universal = True
    setup_tool_name = ""

    async def wait_for_trigger(self):  # pragma: no cover — never started
        return None


# ─────────────────────────────────────────────────────────────────────
# Fixtures — patch the LLM seam, build a real Agent.
# ─────────────────────────────────────────────────────────────────────


@pytest.fixture
def llm_box(monkeypatch):
    """Patch BOTH ``create_llm_provider`` import sites so every Agent
    (and every sub-agent the manager spawns) gets a deterministic
    :class:`ScriptedLLM`. The box lets a test set the script before
    constructing the agent."""

    class _Box:
        def __init__(self) -> None:
            self.script: list = ["OK"]

        def set(self, script: list) -> None:
            self.script = script

    box = _Box()

    def _fake_create(config, llm=None):
        return llm if llm is not None else ScriptedLLM(box.script)

    monkeypatch.setattr(_bootstrap_llm, "create_llm_provider", _fake_create)
    monkeypatch.setattr(_agent_init, "create_llm_provider", _fake_create)
    return box


@pytest.fixture
def make_agent(llm_box, tmp_path):
    """Build a real, fully-wired :class:`Agent` with stub I/O.

    The default output is swapped for an :class:`OutputRecorder` so the
    workflows can assert on observable output side effects.
    """

    def _build(
        *,
        script: list | None = None,
        named_outputs: dict[str, OutputConfigItem] | None = None,
    ) -> Agent:
        if script is not None:
            llm_box.set(script)
        cfg = AgentConfig(
            name="modules_agent",
            model="gpt-4",
            provider="openai",
            api_key_env="",
            system_prompt="You are an integration-test agent.",
            include_tools_in_prompt=True,
            include_hints_in_prompt=False,
            tool_format="bracket",
            agent_path=tmp_path,
            input=InputConfig(type="none"),
            output=OutputConfig(
                type="stdout",
                named_outputs=named_outputs or {},
            ),
        )
        agent = Agent(cfg, pwd=str(tmp_path))
        recorder = OutputRecorder()
        agent.output_router.default_output = recorder
        agent._recorder = recorder
        return agent

    return _build


# ─────────────────────────────────────────────────────────────────────
# The workflows.
# ─────────────────────────────────────────────────────────────────────


class TestModulesIntegration:
    """End-to-end workflows exercising each ``modules/`` protocol through
    a real :class:`Agent`."""

    async def test_plugin_hooks_wrap_a_real_tool_call(
        self, make_agent, tmp_path, monkeypatch
    ):
        """plugin protocol — the FULL hook surface fires through a real
        agent run: tool pre/post hooks (incl. arg rewrite + a
        ``PluginBlockError`` veto), LLM pre/post hooks, lifecycle
        callbacks (``on_load`` / ``on_agent_start`` / ``on_event`` /
        ``on_agent_stop`` / ``on_unload``), runtime prompt contribution,
        and ``applies_to`` declarative gating.

        Mirrors: ``core/jobs/executor.py`` wrapping ``tool.execute``,
        ``core/controller/controller.py`` firing ``pre_llm_call`` /
        ``post_llm_call``, ``core/agent.py`` + ``agent_lifecycle`` +
        ``agent_handlers`` firing the lifecycle callbacks, and
        ``PluginManager._applicable_plugins`` enforcing ``applies_to``.
        """
        # The controller loops within ONE _process_event until a turn
        # produces no tool call — so each turn here is a tool-call
        # response followed by a plain-text wrap-up.
        agent = make_agent(
            script=[
                # Turn 1 (input "run rewrite"): tool call, then wrap-up.
                ScriptEntry(
                    "[/recorder]@@msg=rewrite-me\n[recorder/]", match="rewrite"
                ),
                ScriptEntry("rewrite turn done", match="rewritten-by-plugin"),
                # Turn 2 (input "run forbidden"): blocked tool, then wrap-up.
                # ``match`` must be a substring UNIQUE to the user input —
                # ``"forbidden"`` alone also appears in the block-error tool
                # result ("guardrail blocked: 'forbidden' is not allowed"),
                # which would re-select this tool-call entry on the wrap-up
                # turn and loop the controller forever.
                ScriptEntry(
                    "[/recorder]@@msg=forbidden\n[recorder/]", match="run forbidden"
                ),
                ScriptEntry("forbidden turn done", match="guardrail blocked"),
            ]
        )
        tool = RecordingTool()
        agent.registry.register_tool(tool)
        agent.executor.register_tool(tool)
        probe = VisibilityProbeTool()
        agent.registry.register_tool(probe)
        agent.executor.register_tool(probe)

        plugin = GuardrailPlugin()
        scoped = ScopedPlugin()  # gated OUT — agent name does not match.
        visibility_plugin = ToolVisibilityPlugin()
        mgr = PluginManager()
        mgr.register(plugin)
        mgr.register(scoped)
        mgr.register(visibility_plugin)
        agent.plugins = mgr
        agent.controller.plugins = mgr
        # load_all wires the load-context so ``applies_to`` gating is
        # live AND fires the ``on_load`` lifecycle callback.
        ctx = RuntimePluginContext(agent_name="modules_agent", _host_agent=agent)
        await mgr.load_all(ctx)
        assert "on_load" in plugin.lifecycle

        # Runtime prompt contributions are collected only from applicable
        # plugins — guardrail contributes, the gated-out scoped plugin
        # does not.
        contributions = mgr.collect_prompt_contributions(ctx)
        assert "GUARDRAIL-PLUGIN-BANNER: tool calls are policed." in contributions
        assert all("SCOPED" not in c for c in contributions)

        # Tool-visibility contributions merge through the manager and the
        # real Controller applies them to the native schema surface.
        visibility = mgr.collect_tool_visibility(ctx)
        assert visibility == ToolVisibility(
            allowed_tools=frozenset({"recorder"}), allowed_subagents=frozenset()
        )
        assert [s.name for s in agent.controller._get_native_tool_schemas()] == [
            "recorder"
        ]
        assert mgr.disable("tool_visibility") is True
        assert {s.name for s in agent.controller._get_native_tool_schemas()} == {
            "memory",
            "recorder",
            "skill",
            "visibility_probe",
            "fork",
        }
        assert mgr.enable("tool_visibility") is True
        assert [s.name for s in agent.controller._get_native_tool_schemas()] == [
            "recorder"
        ]
        # The same restriction governs the text-format prompt the toggle
        # rebuilt: hidden tools are not listed for the model either.
        listing = agent.get_system_prompt().split("## Available Functions", 1)[1]
        assert "`recorder`" in listing and "`visibility_probe`" not in listing
        assert mgr.disable("tool_visibility") is True
        listing = agent.get_system_prompt().split("## Available Functions", 1)[1]
        assert "`visibility_probe`" in listing
        assert mgr.enable("tool_visibility") is True

        await agent.start()
        # on_agent_start fired on agent.start().
        assert "on_agent_start" in plugin.lifecycle
        try:
            # Turn 1: pre-hook rewrites the arg before the tool runs.
            await agent._process_event(create_user_input_event("run rewrite"))
            assert tool.executed_with == [{"msg": "rewritten-by-plugin"}]
            assert plugin.pre_calls == ["recorder"]
            assert plugin.post_calls == ["recorder"]
            convo_text = " ".join(
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
            )
            # post_tool_execute appended its marker to the output that
            # was fed back to the controller.
            assert "recorder saw: rewritten-by-plugin [post-hook]" in convo_text

            # LLM hooks fired around BOTH turns of this _process_event:
            # the tool-call turn and the wrap-up turn. Each pre-hook saw
            # a non-empty message list.
            assert len(plugin.pre_llm_calls) == 2
            assert all(count > 0 for _model, count in plugin.pre_llm_calls)
            assert "rewrite turn done" in plugin.post_llm_responses
            # on_event observed the user_input trigger event.
            assert EventType.USER_INPUT in plugin.observed_events

            # The ``applies_to``-gated plugin's pre_tool_execute NEVER
            # ran — the manager filtered it out before the hook chain.
            assert scoped.pre_calls == []
            assert tool.executed_with == [{"msg": "rewritten-by-plugin"}]

            # Turn 2: pre-hook raises PluginBlockError -> the executor
            # converts it into the tool result; the real _execute never
            # runs at all for the forbidden arg.
            await agent._process_event(create_user_input_event("run forbidden"))
            assert tool.executed_with == [{"msg": "rewritten-by-plugin"}]
            # pre_tool_execute fired for the blocked call too (and raised);
            # post_tool_execute did NOT (the tool never executed).
            assert plugin.pre_calls == ["recorder", "recorder"]
            assert plugin.post_calls == ["recorder"]
            convo_text = " ".join(
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
            )
            assert "guardrail blocked: 'forbidden' is not allowed" in convo_text
            # Four LLM pre-hook fires total across the two _process_event
            # calls (two turns each).
            assert len(plugin.pre_llm_calls) == 4

            # ── PluginContext accessor surface ──
            # The load-context is a real PluginContext wired to the live
            # agent — every typed accessor resolves to the agent's own
            # collaborator, not a stub.
            assert ctx.host_agent is agent
            assert ctx.registry is agent.registry
            assert ctx.controller is agent.controller
            assert ctx.subagent_manager is agent.subagent_manager
            assert ctx.scratchpad is agent.scratchpad
            assert ctx.compact_manager is agent.compact_manager
            # No session store attached in this harness → None, not a crash.
            assert ctx.session_store is None
            assert ctx.history_index is None
            # get_state / set_state degrade to no-op without a store.
            ctx.set_state("k", "v")
            assert ctx.get_state("k") is None
            # inject_message_before_llm queues onto the controller.
            ctx.inject_message_before_llm("user", "INJECTED-PREAMBLE")
            assert agent.controller._pending_injections == [
                {"role": "user", "content": "INJECTED-PREAMBLE"}
            ]
            # inject_event has the event on the agent's queue when it returns.
            ctx.inject_event(create_user_input_event("queued-by-plugin"))
            assert [env.event.content for env in agent._event_inbox.drain_all()] == [
                "queued-by-plugin"
            ]

            # ── Manager introspection + enable/disable surface ──
            # All three plugins are registered; list_plugins reports them
            # with enabled flags, ordered by priority (guardrail=10 <
            # scoped=20 < tool_visibility=50).
            listed = mgr.list_plugins()
            assert [p["name"] for p in listed] == [
                "guardrail",
                "scoped",
                "tool_visibility",
            ]
            assert all(p["enabled"] for p in listed)
            assert mgr.get_plugin("guardrail") is plugin
            assert mgr.get_plugin("no_such") is None
            assert len(mgr) == 3 and bool(mgr) is True
            # Disable then re-enable the guardrail plugin.
            assert mgr.disable("guardrail") is True
            assert mgr.is_enabled("guardrail") is False
            assert plugin not in mgr._applicable_plugins()
            assert mgr.enable("guardrail") is True
            assert mgr.is_enabled("guardrail") is True
            # Disabling an unknown plugin returns False.
            assert mgr.disable("ghost") is False
            # list_plugins_with_options surfaces the (empty) option schema.
            with_opts = mgr.list_plugins_with_options()
            assert {p["name"] for p in with_opts} == {
                "guardrail",
                "scoped",
                "tool_visibility",
            }
            assert all(p["schema"] == {} and p["options"] == {} for p in with_opts)
            # set_plugin_options on an unknown plugin raises KeyError.
            with pytest.raises(KeyError):
                mgr.set_plugin_options("ghost", {})
            # runtime_services + termination checkers: neither plugin
            # contributes any, so both collectors come back empty.
            assert mgr.collect_runtime_services(ctx) == {}
            assert mgr.collect_termination_checkers() == []
            assert mgr.collect_commands() == []

            # Runtime option changes must preserve the real tool-call budget.
            budget = BudgetPlugin(tool_call_budget={"hard": 1})
            mgr.register(budget)
            await mgr.load_pending()
            first = await agent.executor.submit(
                "recorder", {"msg": "budgeted"}, is_direct=True
            )
            assert (await agent.executor.wait_for(first)).success
            assert budget.budgets.tool_call.used == 1
            mgr.set_plugin_options("budget", {"tool_call_budget": {"hard": 2}})
            assert budget.budgets.tool_call.used == 1
            second = await agent.executor.submit(
                "recorder", {"msg": "last"}, is_direct=True
            )
            assert (await agent.executor.wait_for(second)).success
            mgr.set_plugin_options(
                "budget", {"tool_call_budget": {"soft": 1, "hard": 2}}
            )
            blocked = await agent.executor.submit(
                "recorder", {"msg": "over"}, is_direct=True
            )
            assert not (await agent.executor.wait_for(blocked)).success
            assert tool.executed_with[-2:] == [{"msg": "budgeted"}, {"msg": "last"}]
            assert mgr.unregister("budget") is True

            sandbox = SandboxPlugin(fs_read="workspace")
            mgr.register(sandbox)
            work = tmp_path / "workspace"
            outside = tmp_path / "outside"
            work.mkdir()
            outside.mkdir()
            (work / "allowed.txt").write_text("inside")
            (outside / "blocked.txt").write_text("outside")
            agent.executor._working_dir = work
            agent.executor._path_guard = None
            agent.executor.register_tool(GlobTool())
            allowed_job = await agent.executor.submit(
                "glob",
                {
                    "path": work.as_uri(),
                    "pattern": "*.txt",
                    "gitignore": False,
                },
                is_direct=True,
            )
            allowed = await agent.executor.wait_for(allowed_job)
            assert allowed.error is None
            assert "allowed.txt" in allowed.output
            denied_job = await agent.executor.submit(
                "glob",
                {
                    "path": str(outside),
                    "pattern": "*.txt",
                },
                is_direct=True,
            )
            denied = await agent.executor.wait_for(denied_job)
            assert "SandboxViolation[fs_read]" in denied.error
            assert "blocked.txt" not in denied.output

            async def run(name: str, args: dict[str, Any]) -> Any:
                job = await agent.executor.submit(name, args, is_direct=True)
                return await agent.executor.wait_for(job)

            # Declared network use is gated live: a plugin-contributed function
            # tool and web_fetch both, and a held network_policy follows edits.
            mgr.register(NetworkProbePlugin())
            agent.refresh_plugin_tools()
            agent.executor.register_tool(WebFetchTool())
            policy = mgr.collect_runtime_services(ctx)["network_policy"]
            assert policy.mode == "allow" and policy.check("evil.test", 443) is None
            mgr.set_plugin_options("sandbox", {"network_allowlist": ["ok.test"]})
            probed = await run("net_probe", {"target": "https://ok.test/a"})
            assert probed.error is None
            assert probed.output.startswith("probed https://ok.test/a")
            for name, key in (("net_probe", "target"), ("web_fetch", "url")):
                refused = await run(name, {key: "https://evil.test/a"})
                assert refused.error == (
                    f"SandboxViolation[network]: {name}: host 'evil.test' not "
                    "allowlisted (https://evil.test/a)"
                )
            assert policy.check("evil.test", 443) == "host 'evil.test' not allowlisted"
            unparseable = await run("net_probe", {"target": "http://[::1"})
            assert unparseable.error == (
                "SandboxViolation[network]: net_probe: unparseable URL (http://[::1)"
            )
            mgr.set_plugin_options("sandbox", {"network": "deny"})
            assert policy.mode == "deny"
            assert policy.check("ok.test", 443) == "network access denied"
            refused = await run("net_probe", {"target": "https://ok.test/a"})
            assert "net_probe: network access denied" in refused.error
            mgr.set_plugin_options(
                "sandbox", {"network": "default", "network_allowlist": []}
            )
            assert policy.check("evil.test", 443) is None
            assert mgr.unregister("net_probe") is True

            # A held write_policy gives a write outside a tool call the write
            # tool's decision, against the agent's current directory.
            monkeypatch.setattr(roots, "temp_roots", lambda: [])
            await sandbox.on_load(ctx)
            writes = mgr.collect_runtime_services(ctx)["write_policy"]
            agent.executor.register_tool(WriteTool())
            assert writes.check("downloads/page.pdf") is None
            assert writes.check(work / "downloads" / "page.pdf") is None
            refused = await run("write", {"path": str(outside / "x"), "content": "x"})
            assert "outside working directory" in refused.error
            assert "outside working directory" in writes.check(outside / "x")
            assert not (outside / "x").exists()
            mgr.set_plugin_options("sandbox", {"fs_write": "deny"})
            assert "fs_write=deny" in writes.check("downloads/page.pdf")
            mgr.set_plugin_options("sandbox", {"fs_write": "default"})
            assert writes.check("downloads/page.pdf") is None

            # A relative write follows the agent's working directory as it moves.
            agent.workspace.set(outside)
            assert writes.check("x") is None
            assert "outside working directory" in writes.check(work / "x")
            agent.workspace.set(work)

            # Every tool call, a fork's included, carries the held services
            # themselves; a disabled sandbox publishes none, and a held one
            # keeps the last options until the same objects come back.
            def services(build=agent.executor._build_tool_context) -> dict:
                return build().runtime_services

            fork = SimpleNamespace(config=SimpleNamespace(name="fork"))
            for build in (
                agent.executor._build_tool_context,
                fork_tool_context(agent.executor._build_tool_context, fork),
            ):
                assert services(build)["network_policy"] is policy
                assert services(build)["write_policy"] is writes
            mgr.set_plugin_options("sandbox", {"network_allowlist": ["ok.test"]})
            assert mgr.disable("sandbox") is True
            assert "network_policy" not in services()
            assert "write_policy" not in services()
            assert policy.check("evil.test", 443) == "host 'evil.test' not allowlisted"
            assert mgr.enable("sandbox") is True
            await mgr.load_pending()
            assert services()["network_policy"] is policy
            assert services()["write_policy"] is writes
            mgr.set_plugin_options("sandbox", {"network_allowlist": []})
            if confinement_backend() is not None:
                # pytest's base temp lies under /tmp on Linux, a writable root.
                monkeypatch.setattr(roots, "temp_roots", lambda: [])
                # The kernel, not the command, decides: a shell that deletes
                # outside the workspace fails, writes inside it still land.
                agent.executor.register_tool(ShellTool())
                rm_job = await agent.executor.submit(
                    "bash",
                    {"command": f"rm -f '{outside / 'blocked.txt'}'"},
                    is_direct=True,
                )
                rm_result = await agent.executor.wait_for(rm_job)
                assert rm_result.exit_code != 0
                assert (outside / "blocked.txt").read_text(
                    encoding="utf-8"
                ) == "outside"
                write_job = await agent.executor.submit(
                    "bash", {"command": "echo made > made.txt"}, is_direct=True
                )
                assert (await agent.executor.wait_for(write_job)).exit_code == 0
                assert (work / "made.txt").read_text(encoding="utf-8") == "made\n"
            # Once locked, neither a disable nor a workspace move can widen it.
            mgr.set_plugin_options("sandbox", {"locked": True})
            with pytest.raises(PluginLockedError):
                agent.workspace.set(outside)
            with pytest.raises(PluginLockedError):
                mgr.disable("sandbox")
            assert agent.executor._working_dir == work
            assert mgr.is_enabled("sandbox")
            # should_proceed with no veto hooks → True (nothing vetoes).
            assert (
                await mgr.should_proceed("on_compact_start", context_length=10) is True
            )
        finally:
            await agent.stop()
        # on_agent_stop fired during agent.stop().
        assert "on_agent_stop" in plugin.lifecycle
        # Explicit teardown fires on_unload.
        await mgr.unload_all()
        assert plugin.lifecycle[-1] == "on_unload"

        # Contexts from two real creatures share a store but keep plugin state private.
        other = make_agent()
        other.config.name = "other_modules_agent"
        state_path = tmp_path / "plugin-state.kohakutr"
        with closing(SessionStore(state_path)) as store:
            agent.attach_session_store(store)
            other.attach_session_store(store)
            peer = RuntimePluginContext(
                agent_name=other.config.name,
                _host_agent=other,
                _plugin_name=ctx._plugin_name,
            )
            ctx.set_state("turns", 7)
            peer.set_state("turns", 2)
            assert ctx.get_state("turns") == 7
            assert peer.get_state("turns") == 2
        with closing(SessionStore(state_path)) as reopened:
            agent.attach_session_store(reopened)
            other.attach_session_store(reopened)
            assert ctx.get_state("turns") == 7
            assert peer.get_state("turns") == 2

        # ── repeat_guard: on by default, stops a model that repeats a failing call ──
        fail = "[/recorder]@@msg=explode\n[recorder/]"
        looper = make_agent(
            script=[
                ScriptEntry(fail, match="loop explode"),
                *[ScriptEntry(fail, match="deliberate explosion") for _ in range(4)],
                ScriptEntry(
                    "[/recorder]@@msg=calm\n[recorder/]",
                    match="repeating it will fail the same way",
                ),
                ScriptEntry("gave up looping", match="recorder saw: calm"),
                ScriptEntry(fail, match="explode again"),
                ScriptEntry("fresh turn done", match="deliberate explosion"),
            ]
        )
        assert looper.plugins.is_enabled("repeat_guard")
        assert "repeat_guard" in looper.plugins.default_on_names()
        looped = RecordingTool()
        looper.registry.register_tool(looped)
        looper.executor.register_tool(looped)
        await looper.start()
        try:
            await looper._process_event(create_user_input_event("loop explode"))
            # The model asked five times; only the first three reached the tool.
            assert looped.executed_with == [{"msg": "explode"}] * 3 + [{"msg": "calm"}]
            convo_text = " ".join(
                m.get_text_content()
                for m in looper.controller.conversation.get_messages()
            )
            block = (
                "This exact call to recorder failed 3 times in a row with the same "
                "arguments: recorder failed: deliberate explosion. Change the "
                "arguments or take another approach; repeating it will fail the "
                "same way."
            )
            assert convo_text.count(block) == 2
            assert "gave up looping" in convo_text

            # A new user turn starts clean: the same call runs again.
            await looper._process_event(create_user_input_event("explode again"))
            assert looped.executed_with[-1] == {"msg": "explode"}
            assert len(looped.executed_with) == 5

            # A lower limit applies to the open streak; option 0 turns the guard off.
            looper.plugins.set_plugin_options("repeat_guard", {"repeat_failures": 1})
            job = await looper.executor.submit(
                "recorder", {"msg": "explode"}, is_direct=True
            )
            assert "failed 1 times" in (await looper.executor.wait_for(job)).error
            assert len(looped.executed_with) == 5
            looper.plugins.set_plugin_options("repeat_guard", {"repeat_failures": 0})
            for runs in (6, 7):
                job = await looper.executor.submit(
                    "recorder", {"msg": "explode"}, is_direct=True
                )
                result = await looper.executor.wait_for(job)
                assert "deliberate explosion" in result.error
                assert len(looped.executed_with) == runs
        finally:
            await looper.stop()

    async def test_trigger_produces_event_and_drives_a_turn(self, make_agent):
        """trigger protocol — a real :class:`TimerTrigger` is hot-plugged
        onto the running agent, its ``wait_for_trigger`` produces a
        ``TriggerEvent``, the :class:`TriggerManager` feeds it into
        ``_process_event``, the controller runs a turn off it; then a
        :class:`SchedulerTrigger` is installed via the universal
        :class:`CallableTriggerTool` (a real LLM-driven tool call),
        and its resume-dict round-trips.

        Mirrors: ``core/trigger_manager.py._run_loop`` →
        ``Agent._process_event`` and
        ``modules/trigger/callable.py.CallableTriggerTool``.
        """
        # Turn 2 installs a scheduler via the universal trigger tool.
        agent = make_agent(
            script=[
                ScriptEntry(
                    "timer acknowledged", match="heartbeat check", delay_per_chunk=0.05
                ),
                ScriptEntry(
                    "[/add_schedule]@@every_minutes=30\n@@prompt=cron tick\n"
                    "[add_schedule/]",
                    match="install a schedule",
                ),
                ScriptEntry("schedule installed", match="trigger_id="),
            ]
        )
        # Register the universal CallableTriggerTool for SchedulerTrigger
        # exactly as the bootstrap layer exposes setup-able triggers.
        sched_tool = CallableTriggerTool(SchedulerTrigger)
        assert sched_tool.tool_name == "add_schedule"
        assert sched_tool.description.startswith("**Trigger**:")
        agent.registry.register_tool(sched_tool)
        agent.executor.register_tool(sched_tool)

        fired: list = []
        processed = asyncio.get_running_loop().create_future()
        original = agent.post_event

        def _spy(event):
            fired.append(event)
            turn_end = original(event)
            turn_end.add_done_callback(lambda end: processed.set_result(end.result()))
            return turn_end

        # observe events the manager queues
        agent.trigger_manager._post_event = _spy

        await agent.start()
        try:
            # immediate=True so the first wait_for_trigger fires at once.
            trigger = TimerTrigger(
                interval=100.0, prompt="heartbeat check", immediate=True
            )
            trigger_id = await agent.add_trigger(trigger, trigger_id="hb")
            assert trigger_id == "hb"

            assert (await asyncio.wait_for(processed, timeout=10)).status == "ok"

            assert len(fired) == 1
            event = fired[0]
            assert event.type == EventType.TIMER
            assert event.content == "heartbeat check"

            # The controller ran a real turn off the trigger event.
            last = agent.controller.conversation.get_last_assistant_message()
            assert last is not None
            assert "timer acknowledged" in last.get_text_content()

            # The TimerTrigger serialises for session persistence.
            assert trigger.to_resume_dict()["prompt"] == "heartbeat check"

            # Hot-unplug the trigger — the manager stops + drops it.
            removed = await agent.remove_trigger("hb")
            assert removed is True
            assert agent.trigger_manager.get("hb") is None

            # Now drive a real turn where the LLM installs a SchedulerTrigger
            # via the universal CallableTriggerTool. The tool validates args,
            # builds the trigger, and registers it with the TriggerManager.
            ids_before = {ti.trigger_id for ti in agent.trigger_manager.list()}
            await agent._process_event(
                create_user_input_event("install a schedule please")
            )
            ids_after = {ti.trigger_id for ti in agent.trigger_manager.list()}
            new_ids = ids_after - ids_before
            assert len(new_ids) == 1
            new_id = next(iter(new_ids))
            installed = agent.trigger_manager._triggers[new_id]
            assert isinstance(installed, SchedulerTrigger)
            # Bracket-format args arrive as strings; the tool forwards them
            # verbatim into the trigger constructor.
            assert installed.every_minutes == "30"
            assert installed.prompt == "cron tick"

            # The installed scheduler's resume-dict round-trips back to an
            # equivalent trigger — the contract session persistence relies on.
            resumed = SchedulerTrigger.from_resume_dict(installed.to_resume_dict())
            assert resumed.every_minutes == "30"
            assert resumed.prompt == "cron tick"

            # ── SchedulerTrigger clock math: each mode computes a positive
            # wait that lands within its window. These are pure functions
            # the scheduler's wait_for_trigger relies on. ──
            every = SchedulerTrigger(every_minutes=30, prompt="p")
            wait_every = every._seconds_until_next()
            # Next 30-min slot is at most 30 minutes away, strictly future.
            assert 0 < wait_every <= 30 * 60
            hourly = SchedulerTrigger(hourly_at=15, prompt="p")
            wait_hourly = hourly._seconds_until_next()
            assert 0 < wait_hourly <= 60 * 60
            daily = SchedulerTrigger(daily_at="03:30", prompt="p")
            wait_daily = daily._seconds_until_next()
            assert 0 < wait_daily <= 24 * 60 * 60
            # No mode set → 60s fallback.
            assert SchedulerTrigger(prompt="p")._seconds_until_next() == 60

            # ── CallableTriggerTool error surface (real ToolContext) ──
            # Build the tool's parameter schema — the adapter injects an
            # optional ``name`` arg in front of the trigger class's schema.
            schema = sched_tool.get_parameters_schema()
            assert "name" in schema["properties"]
            assert "every_minutes" in schema["properties"]
            assert schema["properties"]["prompt"]["type"] == "string"
            assert "prompt" in schema["required"]
            # Full documentation renders the trigger-tool header + params.
            full_doc = sched_tool.get_full_documentation()
            assert "# add_schedule" in full_doc
            assert "**Trigger tool.**" in full_doc
            assert "- `prompt` (string) (required)" in full_doc

            # Calling _execute with no ToolContext → clean error result.
            no_ctx = await sched_tool._execute({"prompt": "x"}, context=None)
            assert no_ctx.exit_code == 1
            assert "requires a ToolContext" in no_ctx.error
            # Missing the required ``prompt`` arg → validation error result.
            tool_ctx = ToolContext(
                agent_name=agent.config.name,
                session=getattr(agent, "session", None),
                working_dir=agent.config.agent_path,
                agent=agent,
            )
            missing = await sched_tool._execute({"every_minutes": 5}, context=tool_ctx)
            assert missing.exit_code == 1
            assert "Missing required arg(s)" in missing.error
            assert "prompt" in missing.error
            # A valid call through _execute installs a real trigger and
            # returns a confirmation carrying the trigger id.
            ok = await sched_tool._execute(
                {"name": "explicit-id", "every_minutes": 10, "prompt": "ten-min tick"},
                context=tool_ctx,
            )
            assert ok.exit_code == 0
            assert ok.metadata["trigger_id"] == "explicit-id"
            assert "explicit-id" in ok.output
            installed2 = agent.trigger_manager._triggers["explicit-id"]
            assert isinstance(installed2, SchedulerTrigger)
            # Re-using a trigger_id that's already registered → error result.
            dup = await sched_tool._execute(
                {"name": "explicit-id", "every_minutes": 10, "prompt": "dup"},
                context=tool_ctx,
            )
            assert dup.exit_code == 1
            assert "explicit-id" in dup.error

            # ── CallableTriggerTool constructor guards ──
            # A trigger class that is not ``universal`` cannot be exposed.
            with pytest.raises(ValueError, match="not universal"):
                CallableTriggerTool(_NotUniversalTrigger)
            # A universal class with no ``setup_tool_name`` is rejected too.
            with pytest.raises(ValueError, match="setup_tool_name"):
                CallableTriggerTool(_UniversalNoNameTrigger)
        finally:
            await agent.stop()

    async def test_subagent_dispatch_and_routing(self, make_agent, tmp_path):
        """subagent protocol — a real :class:`SubAgentConfig` is
        registered on the agent, the controller dispatches it via a
        ``[/...]`` block, the :class:`SubAgentManager` spawns it, the
        sub-agent runs its OWN controller loop, and its result routes
        back into the parent.

        Mirrors: ``_dispatch_subagent_event`` → ``spawn_from_event`` →
        background completion → ``_on_bg_complete`` → follow-up
        ``_process_event``.
        """
        # ScriptedLLM matches: the sub-agent's user message contains the
        # task text "summarize the logs"; the parent's turns don't.
        script = [
            ScriptEntry("[/worker]\nsummarize the logs[worker/]", match="dispatch"),
            ScriptEntry("worker: logs look healthy", match="summarize the logs"),
            ScriptEntry("parent: worker finished", match="worker"),
            # Programmatic-spawn turn: the sub-agent answers its own task.
            ScriptEntry("worker: direct task done", match="direct programmatic task"),
        ]
        agent = make_agent(script=script)

        worker_cfg = SubAgentConfig(
            name="worker",
            description="Background worker sub-agent.",
            tools=[],
            system_prompt="You are a worker. Do the task and report back.",
        )
        agent.subagent_manager.register(worker_cfg)
        agent.registry.register_subagent("worker", worker_cfg)
        store = SessionStore(str(tmp_path / "subagent-routing.kohakutr"))
        store.init_meta(
            "subagent-routing",
            "agent",
            str(tmp_path),
            str(tmp_path),
            ["modules_agent"],
        )
        agent.attach_session_store(store)
        assert "worker" in agent.subagent_manager.list_subagents()
        # The registered config is retrievable + projects a SubAgentInfo.
        assert agent.subagent_manager.get_config("worker") is worker_cfg
        info = agent.subagent_manager.get_subagent_info("worker")
        assert info is not None and info.description == "Background worker sub-agent."

        await agent.start()
        try:
            await agent._process_event(create_user_input_event("dispatch the worker"))
            # The sub-agent runs as a background task; the result routes
            # back via a chained _process_event. Wait until the parent
            # controller's wrap-up turn has landed.
            await wait_until(
                lambda: any(
                    "worker finished" in m.get_text_content()
                    for m in agent.controller.conversation.get_messages()
                ),
                timeout=20,
            )

            # The sub-agent ran its own loop and produced a result.
            results = list(agent.subagent_manager._results.values())
            assert len(results) == 1
            sa_result = results[0]
            assert sa_result.success is True
            assert "logs look healthy" in sa_result.output

            # The result routed back into the parent: a follow-up turn
            # ran and the parent controller saw the worker output.
            convo_text = " ".join(
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
            )
            assert "logs look healthy" in convo_text
            last = agent.controller.conversation.get_last_assistant_message()
            assert last is not None
            assert "worker finished" in last.get_text_content()
            first_job_id = next(iter(agent.subagent_manager._results))
            persisted = store.list_subagent_runs(parent="modules_agent", name="worker")
            assert [(row["run"], row["job_id"]) for row in persisted] == [
                (0, first_job_id)
            ]
            assert (
                store.load_subagent_conversation("modules_agent", "worker", 0)
                is not None
            )

            # ── Programmatic spawn path (background=False) ──
            # The same SubAgentManager also drives a direct spawn: the
            # caller awaits completion and the JobStore tracks it.
            job_id = await agent.subagent_manager.spawn(
                "worker", "direct programmatic task", background=False
            )
            direct_result = agent.subagent_manager.get_result(job_id)
            assert direct_result is not None
            assert direct_result.success is True
            assert "direct task done" in direct_result.output
            # The job is recorded in the shared JobStore as DONE.
            status = agent.subagent_manager.get_status(job_id)
            assert status is not None
            assert status.state.value == "done"
            # wait_for on an already-finished job returns the cached result.
            again = await agent.subagent_manager.wait_for(job_id)
            assert again is direct_result

            # ── Error path: spawning an unregistered sub-agent ──
            with pytest.raises(ValueError, match="not registered"):
                await agent.subagent_manager.spawn("ghost", "noop")

            # Cleanup drops the finished job's bookkeeping but keeps results.
            agent.subagent_manager.cleanup(job_id)
            assert job_id not in agent.subagent_manager._tasks
            assert agent.subagent_manager.get_result(job_id) is direct_result

            # ── A task names a file as nobody could open it ──
            # The creature saw where it is; the sub-agent opens it with its first
            # call and hears of its folder, and the card shows what was added.
            deep = tmp_path / "src" / "deep dir" / "设计.py"
            deep.parent.mkdir(parents=True)
            deep.write_text("the right one\n", encoding="utf-8")
            for tool in (GlobTool(), ReadTool()):
                agent.registry.register_tool(tool)
                agent.executor.register_tool(tool)
            reader_cfg = SubAgentConfig(
                name="reader", description="Reads.", tools=["read"]
            )
            agent.subagent_manager.register(reader_cfg)
            agent.registry.register_subagent("reader", reader_cfg)

            class FollowsTheNote(ScriptedLLM):
                """Reads the file that the line below its task names."""

                def _find_entry(self, messages):
                    said = str(messages[-1]["content"])
                    if found := re.search(r"设计\.py = (.+?)\]", said):
                        return ScriptEntry(f"[/read]@@path={found[1]}\n[read/]")
                    return super()._find_entry(messages)

            agent.controller.llm = ScriptedLLM(
                [
                    "[/glob]@@pattern=**/*.py\n[glob/]",
                    "[/reader]\nCheck 设计.py for typos.[reader/]",
                    "checked",
                    "all done",
                ]
            )
            reader_llm = FollowsTheNote(["read it"])
            agent.subagent_manager.llm = reader_llm
            await agent._process_event(create_user_input_event("have it read"))
            await wait_until(lambda: reader_llm.call_count == 2, timeout=20)
            task = (
                "Check 设计.py for typos.\n\n[Known files with these names: "
                "设计.py = src/deep dir/设计.py]"
            )
            asked = reader_llm.call_log[0][-1]["content"]
            assert asked == (
                f"{task}\n\n[Working folder: {tmp_path.as_posix()}. "
                "Relative paths start there.]"
            )
            assert "the right one" in str(reader_llm.call_log[1][-1]["content"])
            cards = [
                row["task"]
                for row in store.get_events("modules_agent")
                if row["type"] == "subagent_call"
            ]
            assert cards[-1] == task
            # A path that is right as written gets no line.
            fine = await agent.subagent_manager.spawn(
                "reader", "Check src/deep dir/设计.py now.", background=False
            )
            assert agent.subagent_manager.get_result(fine) is not None
            assert "Known files" not in str(reader_llm.call_log[-1][1]["content"])
            # What a user types to it while it runs is explained the same way.
            typed = await agent.subagent_manager.spawn("reader", "Wait.")
            agent.subagent_manager.get_live_subagent(typed).push_message("See 设计.py")
            await agent.subagent_manager.wait_for(typed)
            assert "the right one" in str(reader_llm.call_log[-1][-1]["content"])

            class MediaReferenceTool(BaseTool):
                media_policy = MediaPolicy(persist=False, pinned=False)

                @property
                def tool_name(self):
                    return "media_reference"

                @property
                def description(self):
                    return "Return a reference to a local image."

                async def _execute(self, args, **kwargs):
                    return ToolResult(
                        output=[
                            TextPart(text=f"reference: {args['label']}"),
                            ImagePart(
                                url=(tmp_path / f"{args['label']}.png").as_uri(),
                                detail="high",
                            ),
                        ]
                    )

            agent.add_tool(MediaReferenceTool())
            media_llm = ScriptedLLM(
                [
                    "[/media_reference]@@label=first\n[media_reference/]",
                    "first checked",
                    "[/media_reference]@@label=second\n[media_reference/]",
                    "second checked",
                    "[/media_reference]@@label=gone\n[media_reference/]",
                    "never requested",
                ]
            )
            agent.subagent_manager.llm = media_llm
            for index, label in enumerate(("first", "second")):
                name = f"visual_{label}"
                pixels = b"\x89PNG\r\n\x1a\n" + label.encode()
                (tmp_path / f"{label}.png").write_bytes(pixels)
                agent.subagent_manager.register(
                    SubAgentConfig(name=name, tools=["media_reference"])
                )
                media_job = await agent.subagent_manager.spawn(
                    name, "inspect the image", background=False
                )
                assert (
                    agent.subagent_manager.get_result(media_job).output
                    == f"{label} checked"
                )
                delivered = media_llm.call_log[index * 2 + 1][-1]["content"]
                assert isinstance(delivered, list)
                sent = [p["image_url"] for p in delivered if p["type"] == "image_url"]
                inline = base64.b64encode(pixels).decode()
                assert sent == [
                    {"url": f"data:image/png;base64,{inline}", "detail": "high"}
                ]
                saved = json.loads(
                    store.load_subagent_conversation("modules_agent", name, 0)
                )
                # The model gets the pixels; the session keeps the reference.
                reference = (tmp_path / f"{label}.png").as_uri()
                assert saved["messages"][-2]["content"] == [
                    (
                        {**p, "image_url": {**p["image_url"], "url": reference}}
                        if p["type"] == "image_url"
                        else p
                    )
                    for p in delivered
                ]

            # A missing image ends the run before a request, and says which one.
            agent.subagent_manager.register(
                SubAgentConfig(name="visual_gone", tools=["media_reference"])
            )
            media_job = await agent.subagent_manager.spawn(
                "visual_gone", "inspect the image", background=False
            )
            missing = agent.subagent_manager.get_result(media_job)
            assert missing.success is False
            assert (tmp_path / "gone.png").as_uri() in missing.error
            assert "unavailable" in missing.error
            assert len(media_llm.call_log) == 5
            assert agent.controller.conversation.get_image_count() == 0

            # ── SubAgentConfig data surface (real config objects) ──
            # An explicit system_prompt replaces the default text; the extra
            # instructions follow either of them.
            override_cfg = SubAgentConfig(
                name="ovr",
                system_prompt="EXPLICIT OVERRIDE PROMPT",
                extra_prompt="ALSO THIS.",
            )
            assert override_cfg.load_prompt() == (
                "EXPLICIT OVERRIDE PROMPT\n\n"
                "## Additional Instructions\n\nALSO THIS."
            )
            extra_cfg = SubAgentConfig(name="helper", extra_prompt="BE CONCISE.")
            composed = extra_cfg.load_prompt()
            assert composed.startswith("You are a helper sub-agent.")
            assert "## Additional Instructions" in composed
            assert "BE CONCISE." in composed
            # from_dict filters unknown keys to extra.
            from_dict_cfg = SubAgentConfig.from_dict(
                {
                    "name": "fromdict",
                    "context_mode": "queue_append",
                    "modifying_tools": ["write", "edit"],
                    "unknown_key": "lands-in-extra",
                }
            )
            assert from_dict_cfg.modifying_tools == {"write", "edit"}
            assert from_dict_cfg.extra == {"unknown_key": "lands-in-extra"}
            # to_dict lists the tools in order and leaves out ignored settings.
            as_dict = from_dict_cfg.to_dict()
            assert "context_mode" not in as_dict
            assert as_dict["modifying_tools"] == ["edit", "write"]

            # ── Manager prompt projection ──
            # get_subagents_prompt lists every registered config.
            sa_prompt = agent.subagent_manager.get_subagents_prompt()
            assert "## Available Sub-Agents" in sa_prompt
            assert "- worker: Background worker sub-agent." in sa_prompt
            assert not hasattr(agent.subagent_manager, "_max_depth")

            side_llm = ForkableScriptedLLM(
                ["parent remains independent"],
                [
                    ["Side finding: logs are healthy."],
                    ["Follow-up: inspect timestamps."],
                ],
            )
            agent.llm = agent.controller.llm = agent.subagent_manager.llm = side_llm
            before = agent.capture_context()
            replay_before = replay_conversation(store.get_events("modules_agent"))
            assert "worker finished" in str(replay_before)
            # Persistence elsewhere in the session advances its global cursor
            # without changing this parent's effective context.
            _, other_event_id = store.append_event(
                "other_creature", "assistant_message", {"content": "Independent update"}
            )
            command = agent.list_user_commands()["btw"]
            context = UserCommandContext(agent=agent)
            started = await command.execute("What did the logs show?", context)
            assert started.success, started.error
            source = started.data["source"]
            assert source == {
                **before.provenance,
                "event_watermark": source["event_watermark"],
            }
            assert before.provenance["event_watermark"] < other_event_id
            assert (
                other_event_id
                <= source["event_watermark"]
                <= store.max_event_id("modules_agent")
            )
            side_id = started.data["job_id"]
            side_result = await agent.subagent_manager.wait_for(side_id)
            assert side_result.output == "Side finding: logs are healthy."
            assert side_llm.call_count == 0
            assert side_llm.children[0].call_count == 1
            assert "logs look healthy" in str(side_llm.children[0].call_log)
            assert agent.capture_context().messages == before.messages
            assert (
                agent._recorder.activities_of_type("btw_result")[-1].detail
                == side_result.output
            )

            opened = await command.execute(f"--open {side_id}", context)
            assert "What did the logs show?" in opened.output
            assert "Side finding: logs are healthy." in opened.output
            assert "dispatch the worker" not in opened.output
            assert "Private context fork instructions" not in opened.output
            saved_side = store.find_subagent_run(side_id, parent="modules_agent")
            assert saved_side["meta"]["source"] == source
            assert saved_side["meta"]["audience"] == "user"
            assert saved_side["meta"]["inherited_message_count"] == len(before.messages)

            follow = await command.execute(
                f"--continue {side_id} What should I inspect next?", context
            )
            assert follow.success, follow.error
            assert (
                await agent.subagent_manager.wait_for(side_id)
            ).output == "Follow-up: inspect timestamps."
            assert "Side finding: logs are healthy." in str(
                side_llm.children[1].call_log
            )
            assert agent.capture_context().messages == before.messages
            assert side_llm.call_count == 0
            assert [
                (row["run"], row["job_id"])
                for row in store.list_subagent_runs(parent="modules_agent", name="fork")
            ] == [(saved_side["run"], side_id)]

            resumed_llm = ForkableScriptedLLM(
                ["unused"], [["Reopened: timestamps checked."]]
            )
            resumed = await Agent.build(
                AgentConfig(name="modules_agent"),
                llm=resumed_llm,
                io="headless",
                pwd=tmp_path,
            )
            resumed.attach_session_store(store)
            try:
                resumed_command = resumed.list_user_commands()["btw"]
                resumed_context = UserCommandContext(agent=resumed)
                reopened = await resumed_command.execute(
                    f"--open {side_id}", resumed_context
                )
                assert "What did the logs show?" in reopened.output
                assert "Follow-up: inspect timestamps." in reopened.output
                assert "dispatch the worker" not in reopened.output
                continuation = await resumed_command.execute(
                    f"--continue {side_id} Check timestamps", resumed_context
                )
                assert continuation.success, continuation.error
                assert (
                    await resumed.subagent_manager.wait_for(side_id)
                ).output == "Reopened: timestamps checked."
                assert resumed_llm.call_count == 0
                assert "Follow-up: inspect timestamps." in str(
                    resumed_llm.children[0].call_log
                )
                assert (
                    store.find_subagent_run(side_id, parent="modules_agent")["run"]
                    == saved_side["run"]
                )
                assert (
                    store.find_subagent_run(side_id, parent="modules_agent")["meta"][
                        "source"
                    ]
                    == source
                )
            finally:
                await resumed.stop()
            replay_after = replay_conversation(store.get_events("modules_agent"))
            assert replay_after == replay_before
            for side_text in (
                "What did the logs show?",
                "Side finding: logs are healthy.",
                "What should I inspect next?",
                "Follow-up: inspect timestamps.",
                "Check timestamps",
                "Reopened: timestamps checked.",
            ):
                assert side_text not in str(replay_after)
        finally:
            await agent.stop()
            store.close()

    async def test_subagent_model_choice_and_interactive_config(
        self, tmp_path, monkeypatch, caplog
    ):
        """subagent protocol — children resolve their model per creature,
        then globally; a config file that says ``interactive: true`` loads
        with one warning and its child runs as a normal task: it takes the
        parent's workspace boundary, returns its result and ends.
        """
        selected = []

        class WatcherLLM(ScriptedLLM):
            def with_model(self, name):
                selected.append(name)
                return ScriptedLLM(["interactive reply"])

        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        profiles = tmp_path / "llm_profiles.yaml"
        profiles.write_text("subagent_models: {watcher: global-first}\n")
        async with Terrarium() as engine:
            managers = []
            for name in ("alpha", "beta", "fallback"):
                cfg = AgentConfig(
                    name=name,
                    subagent_models=(
                        {"watcher": name} if name != "fallback" else {"other": "unused"}
                    ),
                )
                creature = await engine.add_creature(
                    cfg, llm=WatcherLLM([]), io="headless", start=True
                )
                manager = creature.agent.subagent_manager
                manager.register(SubAgentConfig(name="watcher", max_turns=1))
                managers.append(manager)
            for manager in managers:
                await manager.spawn("watcher", "check", background=False)
            profiles.write_text("subagent_models: {watcher: global-updated}\n")
            await managers[-1].spawn("watcher", "check again", background=False)
            assert selected == ["alpha", "beta", "global-first", "global-updated"]
        selected.clear()

        workspace = tmp_path / "watched-workspace"
        workspace.mkdir()
        (workspace / "inside.txt").write_text("inside workflow marker")
        outside = tmp_path / "outside.txt"
        outside.write_text("outside workflow marker")
        config_path = tmp_path / "config.yaml"
        config_path.write_text(
            "name: older\n"
            "input: {type: none}\n"
            "output: {type: none, controller_direct: false}\n"
            "tool_format: bracket\n"
            "tools: [{name: read, type: builtin}]\n"
            "subagents:\n"
            "  - name: scout\n"
            "    type: custom\n"
            "    description: Watches the workspace.\n"
            "    tools: [read]\n"
            "    interactive: true\n"
            "    context_mode: interrupt_restart\n"
            "    output_to: external\n"
            "    return_as_context: true\n"
            "    max_turns: 3\n",
            encoding="utf-8",
        )
        caplog.clear()
        agent = await Agent.build(
            config_path,
            llm=ScriptedLLM(
                [
                    "[/read]\n@@path=inside.txt\n[read/]",
                    f"[/read]\n@@path={outside.as_posix()}\n[read/]",
                    "guard workflow finished",
                ]
            ),
            io="headless",
            pwd=workspace,
        )
        assert caplog.text.count("sets interactive, which has no effect") == 1
        assert caplog.text.count("sets output_to or output_module") == 1
        assert caplog.text.count("sets return_as_context, which has no effect") == 1
        assert caplog.text.count("sets controller_direct: false") == 1
        assert "'scout'" in caplog.text
        agent.executor._path_guard = PathBoundaryGuard(workspace, mode="block")

        await agent.start()
        try:
            manager = agent.subagent_manager
            job_id = await manager.spawn("scout", "look around", background=False)
            result = manager.get_result(job_id)
            assert result.success is True
            assert result.output == "guard workflow finished"
            transcript = str(manager.get_subagent_conversation(job_id))
            assert "inside workflow marker" in transcript
            assert "Access denied" in transcript
            assert "outside workflow marker" not in transcript
            assert not await manager.send_to_subagent("more", job_id=job_id)
        finally:
            await agent.stop()

    async def test_output_router_state_machine_routes_parse_events(self):
        """output protocol — the :class:`OutputRouter` state machine
        routes every :class:`ParseEvent` variant to the correct sink:
        plain text → default output, ``[/output_<name>]`` blocks → the
        named output module, tool/subagent/command blocks suppress raw
        text while open, secondary outputs receive a copy of ALL text,
        an unknown output target degrades to the default output, and
        the typed-event ``emit()`` bus fans activity + processing
        events.

        Mirrors: ``modules/output/router/parsing.py.route``, the
        ``OutputState`` suppression machine, and ``OutputRouter.emit``
        that ``core/agent_*`` drives during a turn.
        """
        default = OutputRecorder()
        side_channel = OutputRecorder()
        secondary = OutputRecorder()  # observer (e.g. SessionOutput)
        router = OutputRouter(
            default_output=default,
            named_outputs={"side": side_channel},
        )
        router.add_secondary(secondary)
        assert router.get_output_targets() == ["side"]
        await router.start()
        try:
            # 1. Plain text in NORMAL state -> default output.
            await router.route(TextEvent("hello "))

            # 2. A tool block opens: raw text inside is suppressed from
            #    the default output (suppress_tool_blocks defaults True).
            assert router.state.name == "NORMAL"
            await router.route(BlockStartEvent(block_type="tool"))
            assert router.state.name == "TOOL_BLOCK"
            await router.route(TextEvent("@@msg=ignored"))
            await router.route(
                ToolCallEvent(name="recorder", args={"msg": "ignored"}, raw="")
            )
            await router.route(BlockEndEvent(block_type="tool"))

            # 3. Back to NORMAL -> text flows to default again.
            await router.route(TextEvent("world"))

            # 4. A SUB-AGENT block: raw text inside is suppressed from the
            #    default output, the structured SubAgentCallEvent queues.
            await router.route(BlockStartEvent(block_type="subagent"))
            assert router.state.name == "SUBAGENT_BLOCK"
            await router.route(TextEvent("delegate this"))
            await router.route(
                SubAgentCallEvent(name="explore", args={"task": "scan"}, raw="")
            )
            await router.route(BlockEndEvent(block_type="subagent"))

            # 5. An explicit named-output block routes to that module.
            await router.route(
                OutputCallEvent(target="side", content="for the side channel", raw="")
            )

            # 6. An UNKNOWN output target degrades gracefully to the
            #    default output (prefixed) instead of raising.
            await router.route(
                OutputCallEvent(target="nowhere", content="orphaned content", raw="")
            )

            # 7. A command block: text inside is fully swallowed.
            await router.route(BlockStartEvent(block_type="command"))
            assert router.state.name == "COMMAND_BLOCK"
            await router.route(TextEvent("##info recorder##"))
            await router.route(CommandEvent(command="info", args="recorder", raw=""))
            await router.route(BlockEndEvent(block_type="command"))

            await router.flush()

            # Default output saw ONLY the NORMAL-state text — not the
            # tool-block body, not the subagent-block body, not the
            # command-block body.
            assert default.stream_text == "hello world"
            # The unknown-target content fell through to the default
            # output's write() path with an ``[output_<target>]`` prefix.
            assert default.writes == ["[output_nowhere] orphaned content"]
            # Secondary outputs receive a COPY of every text chunk,
            # regardless of suppression state — they're observers.
            assert secondary.stream_text == (
                "hello @@msg=ignoredworlddelegate this##info recorder##"
            )
            # The named output received exactly the routed block.
            assert side_channel.writes == ["for the side channel"]
            # The router queued the structured tool + subagent + command
            # events for the caller (the agent) to dispatch.
            assert [e.name for e in router.pending_tool_calls] == ["recorder"]
            assert [e.name for e in router.pending_subagent_calls] == ["explore"]
            assert [c.command for c in router.pending_commands] == ["info"]
            # And tracked BOTH completed named-outputs for controller
            # feedback — the real "side" target plus the degraded one.
            completed = router.get_and_clear_completed_outputs()
            assert len(completed) == 2
            assert completed[0].target == "side"
            assert completed[0].success is True
            assert completed[1].target == "nowhere(default)"
            assert completed[1].success is True
            # get_and_clear actually cleared the list.
            assert router.get_and_clear_completed_outputs() == []

            # 8. Typed-event bus: emit() fans activity + processing events
            #    to the default + secondary outputs.
            await router.emit(OutputEvent(type="processing_start"))
            await router.emit(
                OutputEvent(type="tool_start", content="recorder running")
            )
            await router.emit(OutputEvent(type="processing_end"))
            assert default.processing_starts == 1
            assert default.processing_ends == 1
            assert ("tool_start", "recorder running") in [
                (a.activity_type, a.detail) for a in default.activities
            ]
            # Secondary saw the activity event too.
            assert "tool_start" in secondary.activity_types()

            # 9. reset() clears pending state + returns to NORMAL.
            await router.route(BlockStartEvent(block_type="tool"))
            router.reset()
            assert router.state.name == "NORMAL"

            # 10. An AssistantImageEvent fans to the default + every
            #     secondary output's on_assistant_image hook. OutputRecorder
            #     inherits the BaseOutputModule no-op, so we just prove the
            #     route() dispatch doesn't raise and stays in NORMAL.
            await router.route(
                AssistantImageEvent(
                    url="https://img.example/cat.png",
                    detail="high",
                    source_type="generated",
                    source_name="dalle",
                    revised_prompt="a cat",
                )
            )
            assert router.state.name == "NORMAL"

            # 11. emit("text") drives the text state machine — the chunk
            #     lands on the default output's stream and the secondary's.
            default.clear_all()
            secondary.clear_all()
            await router.emit(OutputEvent(type="text", content="emitted-text"))
            assert default.stream_text == "emitted-text"
            assert secondary.stream_text == "emitted-text"
            # emit("assistant_image") routes through _handle_assistant_image.
            await router.emit(
                OutputEvent(
                    type="assistant_image",
                    payload={"url": "https://img.example/dog.png"},
                )
            )
            # emit("user_input") + emit("resume_batch") reach the default
            # output's on_user_input / on_resume hooks (no-ops on the
            # recorder, but the dispatch path is exercised).
            await router.emit(OutputEvent(type="user_input", content="hi there"))
            await router.emit(
                OutputEvent(type="resume_batch", payload={"events": [{"type": "x"}]})
            )

            # 12. get_output_feedback formats the completed-output records.
            #     Route a named-output block then read the feedback line.
            await router.route(
                OutputCallEvent(target="side", content="feedback content", raw="")
            )
            feedback = router.get_output_feedback()
            assert feedback is not None
            assert feedback.startswith("## Outputs Sent")
            assert "[side]" in feedback
            assert "feedback content" in feedback
            # Calling it again with nothing pending returns None.
            assert router.get_output_feedback() is None

            # 13. pending_outputs / completed_outputs property accessors.
            assert router.pending_outputs == []
            assert router.completed_outputs == []

            # 14. Widgets: no attached output renders kt.ui until a web
            #     client says hello; then a widget opens, plain recorders
            #     get its fallback text, a message with no agent is dropped.
            assert router.ui_renderers() == {}
            with pytest.raises(RendererUnavailable):
                await router.widgets.open("kt.ui", {})
            web_frames = asyncio.Queue()
            web = StreamOutput("modules_agent", web_frames, [])
            router.add_secondary(web)
            web.set_client_renderers({"kt.ui": 1})
            assert router.ui_renderers() == {"kt.ui": 1}
            handle = await router.widgets.open("kt.ui", {}, fallback="A chart")
            assert web_frames.get_nowait()["event_id"] == handle.id
            assert [(a.activity_type, a.detail) for a in secondary.activities][-1] == (
                "widget",
                "A chart",
            )
            stray = WidgetMessage(handle.id, "click")
            assert router.widgets.submit_message(stray) == "dropped"
            await handle.close()
            assert router.widgets.submit_message(stray) == "unknown"
            await router.widgets.drain()
            router.remove_secondary(web)
            assert router.ui_renderers() == {}
        finally:
            await router.stop()

        # ── BaseOutputModule.emit default dispatch (real recorder) ──
        # OutputRecorder.emit() forwards to BaseOutputModule.emit, whose
        # match/case fans each typed event to the legacy hooks. Drive one
        # of each so the default switch is fully exercised.
        rec = OutputRecorder()
        await rec.emit(OutputEvent(type="text", content="base-text"))
        await rec.emit(OutputEvent(type="processing_start"))
        await rec.emit(OutputEvent(type="processing_end"))
        await rec.emit(OutputEvent(type="user_input", content="base-user"))
        await rec.emit(
            OutputEvent(
                type="assistant_image",
                payload={"url": "https://img.example/x.png", "detail": "low"},
            )
        )
        await rec.emit(OutputEvent(type="resume_batch", payload={"events": []}))
        await rec.emit(
            OutputEvent(type="tool_start", content="bash", payload={"job": "j1"})
        )
        # text → write_stream, processing hooks counted, activity recorded.
        assert "base-text" in rec.stream_text
        assert rec.processing_starts == 1 and rec.processing_ends == 1
        assert "tool_start" in rec.activity_types()

        # ── MultiOutputRouter — start/stop/write_to/flush cascade ──
        multi_default = OutputRecorder()
        chan_a = OutputRecorder()
        chan_b = OutputRecorder()
        multi = MultiOutputRouter(multi_default, outputs={"a": chan_a, "b": chan_b})
        await multi.start()
        assert multi_default.is_running is True
        assert chan_a.is_running is True and chan_b.is_running is True
        # write_to delivers to exactly the named module.
        await multi.write_to("a", "for-channel-a")
        assert chan_a.writes == ["for-channel-a"]
        assert chan_b.writes == []
        # Unknown target is a warned no-op, not a crash.
        await multi.write_to("nonexistent", "dropped")
        assert chan_b.writes == []
        await multi.flush()
        assert chan_a._flushed == 1 and chan_b._flushed == 1
        await multi.stop()
        assert chan_a.is_running is False and chan_b.is_running is False

        # ── OutputRouter interactive bus (Phase B) ──
        ibus_default = OutputRecorder()
        ibus = OutputRouter(default_output=ibus_default)
        await ibus.start()
        try:
            # submit_reply for an event nobody is awaiting → (False, unknown).
            accepted, status = ibus.submit_reply_with_status(
                UIReply(event_id="never-emitted", action_id="ok")
            )
            assert accepted is False and status == "unknown"

            # emit_and_wait requires interactive=True and a non-empty id.
            with pytest.raises(ValueError, match="interactive=True"):
                await ibus.emit_and_wait(OutputEvent(type="confirm"))
            with pytest.raises(ValueError, match="non-empty event.id"):
                await ibus.emit_and_wait(OutputEvent(type="confirm", interactive=True))

            # Happy path: a renderer replies before the await resolves.
            evt = OutputEvent(type="confirm", interactive=True, id="evt-1")

            async def _reply_later() -> None:
                await asyncio.sleep(0.02)
                ok = ibus.submit_reply(
                    UIReply(event_id="evt-1", action_id="accept", values={"v": 1})
                )
                assert ok is True

            reply_task = asyncio.create_task(_reply_later())
            reply = await ibus.emit_and_wait(evt)
            await reply_task
            assert reply.event_id == "evt-1"
            assert reply.action_id == "accept"
            assert reply.values == {"v": 1}
            assert reply.is_timeout is False and reply.is_superseded is False

            # Timeout path: nobody replies within the window → __timeout__.
            timed_out = await ibus.emit_and_wait(
                OutputEvent(type="confirm", interactive=True, id="evt-2"),
                timeout_s=0.05,
            )
            assert timed_out.is_timeout is True
            assert timed_out.action_id == "__timeout__"

            # The same interaction over the widget path: a web client gets a
            # kt.confirm widget, answers with widget_msg, and sees the close;
            # the plain recorder keeps receiving the legacy-typed event.
            web_q: asyncio.Queue = asyncio.Queue()
            web = StreamOutput("web", web_q, deque(maxlen=20))
            ibus.add_secondary(web)
            web_agent = SimpleNamespace(output_router=ibus)
            acks: list[dict] = []
            wait = asyncio.create_task(
                ibus.emit_and_wait(
                    OutputEvent(
                        type="confirm",
                        interactive=True,
                        id="evt-3",
                        payload={"prompt": "Ship?"},
                    )
                )
            )
            opened = await asyncio.wait_for(web_q.get(), 1)
            assert opened["type"] == "widget" and opened["event_id"] == "evt-3"
            assert opened["payload"]["renderer"] == "kt.confirm"
            assert opened["payload"]["spec"] == {"prompt": "Ship?"}
            assert ibus_default.events[-1].type == "confirm"
            handle_widget_msg(
                {"event_id": "evt-3", "name": "yes", "data": {"why": "ready"}},
                web_agent,
                "web",
                acks.append,
            )
            answered = await wait
            assert (answered.action_id, answered.values) == ("yes", {"why": "ready"})
            assert acks[-1]["status"] == "accepted"
            closed = await asyncio.wait_for(web_q.get(), 1)
            assert closed["type"] == "widget_close"
            assert closed["payload"] == {
                "reason": "replied",
                "action_id": "yes",
                "values": {"why": "ready"},
            }
            ibus.remove_secondary(web)
        finally:
            await ibus.stop()

    async def test_user_command_runs_against_live_agent(self, make_agent):
        """user_command protocol — a real slash command runs against the
        live agent. The AGENT-layer command reads ``context.agent`` (the
        constructed :class:`Agent`) and a consumed command short-circuits
        the LLM entirely.

        Mirrors: ``bootstrap/agent_init.py._try_slash_command_text`` /
        ``_prepare_injected_input`` reached via ``Agent.inject_input``.
        """
        agent = make_agent(
            script=[
                ScriptEntry("LLM saw the reworded text", match="REWORDED"),
                ScriptEntry("LLM saw the unknown command", match="unknown-command"),
            ]
        )
        # Register our commands on the input module's dispatcher, exactly
        # as ``_init_user_commands`` wires the builtins.
        ping = PingCommand()
        reword = RewordCommand()
        context = UserCommandContext(
            agent=agent, session=getattr(agent, "session", None)
        )
        agent.input.set_user_commands({"ping": ping, "reword": reword}, context)

        await agent.start()
        try:
            llm_calls_before = agent.llm.call_count
            # A consumed slash command: handled pre-LLM, never reaches
            # the controller.
            await agent.inject_input("/ping hello-world")

            # The command consumed the input — the LLM never ran.
            assert agent.llm.call_count == llm_calls_before
            # No assistant turn was produced.
            assert agent.controller.conversation.get_last_assistant_message() is None
            # The command's output surfaced via the output router as a
            # command_result activity.
            results = agent._recorder.activities_of_type("command_result")
            assert len(results) == 1
            assert results[0].detail == "pong from modules_agent: hello-world"

            # The ALIAS ``/p`` resolves to the same PingCommand.
            await agent.inject_input("/p via-alias")
            assert agent.llm.call_count == llm_calls_before
            results = agent._recorder.activities_of_type("command_result")
            assert len(results) == 2
            assert results[1].detail == "pong from modules_agent: via-alias"

            # A command that returns an error surfaces as a command_error
            # activity and still does NOT reach the LLM.
            await agent.inject_input("/ping boom")
            assert agent.llm.call_count == llm_calls_before
            errors = agent._recorder.activities_of_type("command_error")
            assert len(errors) == 1
            assert errors[0].detail == "ping refused: 'boom' is not allowed"

            # A NON-consuming command rewrites the input; the rewritten
            # text flows through to the LLM as a real user turn.
            await agent.inject_input("/reword fix this please")
            assert agent.llm.call_count == llm_calls_before + 1
            last = agent.controller.conversation.get_last_assistant_message()
            assert last is not None
            assert "LLM saw the reworded text" in last.get_text_content()
            convo_text = " ".join(
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
            )
            assert "REWORDED: fix this please" in convo_text

            # An unknown slash command falls through to the LLM as input.
            await agent.inject_input("/unknown-command still text")
            assert agent.llm.call_count == llm_calls_before + 2

            # ── Slash-to-skill fallback (input/base.py _dispatch_skill_slash) ──
            # A ``/<skill-name>`` that doesn't shadow a registered command
            # resolves against the agent's SkillRegistry and rewrites the
            # turn into a skill-invocation preamble.
            agent.skills.add(
                Skill(
                    name="deploy",
                    description="Deploy the service.",
                    body="STEP 1: smoke test.",
                    origin="user",
                )
            )
            # try_user_command on a non-slash string returns None directly.
            assert await agent.input.try_user_command("not a slash") is None
            # /deploy resolves to a non-consuming skill turn.
            skill_result = await agent.input.try_user_command("/deploy now")
            assert skill_result is not None
            assert skill_result.consumed is False
            assert "deploy" in skill_result.output.lower()
            # An unknown /name matches neither a command nor a skill → None.
            assert await agent.input.try_user_command("/totally-unknown x") is None
            # A disabled skill returns an error result (not a silent drop).
            agent.skills.disable("deploy")
            disabled_result = await agent.input.try_user_command("/deploy again")
            assert disabled_result is not None
            assert disabled_result.error is not None
            assert "disabled" in disabled_result.error
            agent.skills.enable("deploy")

            # is_running reflects the running input module.
            assert agent.input.is_running is True
        finally:
            await agent.stop()

    async def test_tool_executes_direct_mode_feeds_controller(
        self, make_agent, tmp_path
    ):
        """tool protocol — a real DIRECT-mode tool is dispatched by the
        controller from a ``[/...]`` block, the executor runs it, and the
        result is fed back into the controller's conversation so the next
        LLM turn can see it.

        Mirrors: ``core/agent/turn/handlers.py._dispatch_tool_event`` →
        ``core/jobs/executor.py.submit`` → result collection back into the
        controller loop.
        """
        agent = make_agent(
            script=[
                # Turn 1: single direct tool call → wrap-up.
                ScriptEntry(
                    "[/recorder]@@msg=direct-mode\n[recorder/]", match="use the tool"
                ),
                ScriptEntry("tool result received", match="recorder saw: direct-mode"),
                # Turn 2: TWO tool calls in one response → parallel dispatch.
                ScriptEntry(
                    "[/recorder]@@msg=first\n[recorder/]\n"
                    "[/recorder]@@msg=second\n[recorder/]",
                    match="run two tools",
                ),
                ScriptEntry("both tools done", match="recorder saw: second"),
                # Turn 3: a tool that returns an error result.
                ScriptEntry(
                    "[/recorder]@@msg=explode\n[recorder/]", match="trigger a failure"
                ),
                ScriptEntry("handled the failure", match="deliberate explosion"),
                ScriptEntry(
                    "[/grep]@@pattern=MATCH\n@@glob=*.log\n[grep/]",
                    match="search with ignore rules",
                ),
                ScriptEntry("filtered search done", match="keep.log:1: MATCH kept"),
                ScriptEntry(
                    "[/glob]@@pattern=*.log\n@@gitignore=false\n[glob/]",
                    match="list including ignored logs",
                ),
                ScriptEntry("unfiltered listing done", match="drop.log"),
                ScriptEntry(
                    f"[/canvas_image]@@path={tmp_path / 'out.png'}\n[canvas_image/]",
                    match="publish first image",
                ),
                ScriptEntry("first image published", match="kept in the session"),
                ScriptEntry(
                    f"[/canvas_image]@@path={tmp_path / 'out.png'}\n[canvas_image/]",
                    match="publish updated image",
                ),
                ScriptEntry("updated image published", match="kept in the session"),
                ScriptEntry(
                    "[/grep]@@pattern=MATCH\n@@path=grep.txt\n@@limit=5\n[grep/]",
                    match="search the text",
                ),
                ScriptEntry("search complete", match="Showing 5 matches from grep.txt"),
                ScriptEntry(
                    "[/grep]@@pattern=MATCH\n@@glob=src\\**\\*.txt\n"
                    "@@limit=1\n[grep/]",
                    match="search recursive paths",
                ),
                ScriptEntry("recursive search complete", match="a.txt:2: MATCH"),
                ScriptEntry(
                    "[/glob]@@pattern=src\\**\\*.txt\n[glob/]",
                    match="list recursive paths",
                ),
                ScriptEntry("recursive listing complete", match="a.txt"),
                ScriptEntry("[/adjust_view][adjust_view/]", match="only errors here"),
                ScriptEntry(
                    "[/adjust_view]\n@@view=session.trace:web\n"
                    "@@action=set_errors_only\n"
                    '@@args={"value": true}\n@@revision=7\n[adjust_view/]',
                    match="Views in the user's window",
                ),
                ScriptEntry("errors only is on", match="applied: the user applied"),
            ]
        )
        tool = RecordingTool()
        agent.registry.register_tool(tool)
        agent.executor.register_tool(tool)
        for search_tool in (GrepTool(), GlobTool()):
            agent.registry.register_tool(search_tool)
            agent.executor.register_tool(search_tool)
        canvas_tool = CanvasTool()
        agent.registry.register_tool(canvas_tool)
        agent.executor.register_tool(canvas_tool)
        grep_tool = GrepTool()
        agent.registry.register_tool(grep_tool)
        agent.executor.register_tool(grep_tool)
        glob_tool = GlobTool()
        agent.registry.register_tool(glob_tool)
        agent.executor.register_tool(glob_tool)
        store = SessionStore(str(tmp_path / "canvas.kohakutr"))
        store.init_meta("canvas", "agent", "", str(tmp_path), [agent.config.name])
        agent.attach_session_store(store)
        agent.workspace.set(tmp_path)

        await agent.start()
        try:
            await agent._process_event(create_user_input_event("use the tool"))

            # The tool actually executed in DIRECT mode with the parsed args.
            assert tool.executed_with == [{"msg": "direct-mode"}]

            # The result was fed back: the controller's conversation now
            # contains the tool output, and the follow-up LLM turn ran.
            convo_text = " ".join(
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
            )
            assert "recorder saw: direct-mode" in convo_text
            last = agent.controller.conversation.get_last_assistant_message()
            assert last is not None
            assert "tool result received" in last.get_text_content()
            # Two LLM turns total: the tool-call turn and the wrap-up turn.
            assert agent.llm.call_count == 2

            # ── Parallel dispatch: two tool calls in ONE assistant turn ──
            await agent._process_event(create_user_input_event("run two tools"))
            # Both ran (executor dispatches them concurrently), in order.
            assert tool.executed_with == [
                {"msg": "direct-mode"},
                {"msg": "first"},
                {"msg": "second"},
            ]
            convo_text = " ".join(
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
            )
            assert "recorder saw: first" in convo_text
            assert "recorder saw: second" in convo_text
            last = agent.controller.conversation.get_last_assistant_message()
            assert "both tools done" in last.get_text_content()

            # ── Error path: a tool returning ToolResult(error=...) ──
            await agent._process_event(create_user_input_event("trigger a failure"))
            assert tool.executed_with[-1] == {"msg": "explode"}
            convo_text = " ".join(
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
            )
            # The error text was fed back to the controller so the next
            # turn could react to it.
            assert "recorder failed: deliberate explosion" in convo_text
            last = agent.controller.conversation.get_last_assistant_message()
            assert "handled the failure" in last.get_text_content()
            (tmp_path / ".gitignore").write_text("*.log\n!keep.log\n", encoding="utf-8")
            (tmp_path / "keep.log").write_text("MATCH kept\n", encoding="utf-8")
            (tmp_path / "drop.log").write_text("MATCH ignored\n", encoding="utf-8")
            await agent._process_event(
                create_user_input_event("search with ignore rules")
            )
            outputs = [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
            ]
            grep_output = next(text for text in reversed(outputs) if "## grep_" in text)
            assert "keep.log:1: MATCH kept" in grep_output
            assert "drop.log" not in grep_output
            assert (
                agent.controller.conversation.get_last_assistant_message().get_text_content()
                == "filtered search done"
            )
            await agent._process_event(
                create_user_input_event("list including ignored logs")
            )
            outputs = [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
            ]
            glob_output = next(text for text in reversed(outputs) if "## glob_" in text)
            assert "drop.log" in glob_output and "keep.log" in glob_output
            assert (
                agent.controller.conversation.get_last_assistant_message().get_text_content()
                == "unfiltered listing done"
            )
            image_path = tmp_path / "out.png"
            Image.new("RGB", (2, 2), "red").save(image_path)
            original = image_path.read_bytes()
            await agent._process_event(create_user_input_event("publish first image"))
            artifacts = list((store.artifacts_dir / "canvas_images").rglob("*.png"))
            assert len(artifacts) == 1, [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()[-3:]
            ]
            first_artifact = artifacts[0]
            assert first_artifact.read_bytes() == original
            Image.new("RGB", (2, 2), "blue").save(image_path)
            await agent._process_event(create_user_input_event("publish updated image"))
            artifacts = list((store.artifacts_dir / "canvas_images").rglob("*.png"))
            assert len(artifacts) == 2
            assert first_artifact.read_bytes() == original
            assert {p.read_bytes() for p in artifacts} == {
                original,
                image_path.read_bytes(),
            }
            last = agent.controller.conversation.get_last_assistant_message()
            assert last.get_text_content() == "updated image published"
            (tmp_path / "grep.txt").write_text("MATCH\n" * 20000, encoding="utf-8")
            await agent._process_event(create_user_input_event("search the text"))
            convo_text = "\n".join(
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
            )
            assert "\n5: MATCH" in convo_text
            assert "\n6: MATCH" not in convo_text
            assert "Showing 5 matches from grep.txt; more may exist" in convo_text
            last = agent.controller.conversation.get_last_assistant_message()
            assert last.get_text_content() == "search complete"
            search_dir = tmp_path / "src" / "nested"
            search_dir.mkdir(parents=True)
            (search_dir / "a.txt").write_text("skip\nMATCH\n", encoding="utf-8")
            await agent._process_event(
                create_user_input_event("search recursive paths")
            )
            convo_text = "\n".join(
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
            )
            assert "a.txt:2: MATCH" in convo_text
            last = agent.controller.conversation.get_last_assistant_message()
            assert last.get_text_content() == "recursive search complete"
            await agent._process_event(create_user_input_event("list recursive paths"))
            glob_output = next(
                message.get_text_content()
                for message in reversed(agent.controller.conversation.get_messages())
                if "## glob_" in message.get_text_content()
            )
            named = (search_dir / "a.txt").relative_to(tmp_path).as_posix()
            assert f"\n{named}" in glob_output

            # A search in one folder prints paths that the next call can use, a long
            # list names its folder once, and no match says where it looked.
            async def call(tool_name, **args):
                job = await agent.executor.submit(tool_name, args, is_direct=True)
                return await agent.executor.wait_for(job)

            inside = await call("glob", pattern="**/a.txt", path="src")
            assert named in inside.output.splitlines()
            assert (
                f"{named}:2: MATCH"
                in (await call("grep", pattern="MATCH", path="src")).output
            )
            for tool_name in ("glob", "grep"):
                nothing = await call(tool_name, pattern="nowhere*.x", path="src")
                assert f"src in the working folder {tmp_path.as_posix()}" in (
                    nothing.output
                )
            deep = tmp_path / "packages" / "application" / "components" / "all"
            deep.mkdir(parents=True)
            for number in range(80):
                (deep / f"part{number}.vue").write_text("x", encoding="utf-8")
            first, *rows = (await call("glob", pattern="**/*.vue")).output.splitlines()
            assert first == ".../ = packages/application/components/all/"
            assert sorted(rows) == sorted(f".../part{n}.vue" for n in range(80))

            # A miss names the files the conversation knows, else what a short look finds.
            agent.registry.register_tool(ReadTool())
            agent.executor.register_tool(ReadTool())
            assert (
                "Known files of that name: " + named
                in (await call("read", path="a.txt")).error
            )
            (deep / "unseen.md").write_text("x", encoding="utf-8")
            found = (await call("read", path="unseen.md")).error
            assert found.endswith(": packages/application/components/all/unseen.md")
            nowhere = (await call("read", path="nowhere.md")).error
            assert "There is no file of that name below the working folder" in nowhere

            # Shared recursive matching must also work through both real tools.
            for tool_name, args in (
                ("glob", {"pattern": "src/*/**/[ab].txt"}),
                ("grep", {"pattern": "MATCH", "glob": "src/*/**/[ab].txt"}),
            ):
                job = await agent.executor.submit(tool_name, args, is_direct=True)
                result = await agent.executor.wait_for(job)
                assert result.success, result.error
                assert "a.txt" in result.output
            last = agent.controller.conversation.get_last_assistant_message()
            assert last.get_text_content() == "recursive listing complete"
            target = tmp_path / "patch.txt"
            target.write_bytes(b"a\nb\n")
            agent.executor.register_tool(ReadTool())
            agent.executor.register_tool(EditTool())
            read_job = await agent.executor.submit(
                "read", {"path": str(target)}, is_direct=True
            )
            assert (await agent.executor.wait_for(read_job)).error is None
            edit_job = await agent.executor.submit(
                "edit",
                {"path": str(target), "diff": "@@ -1,0 +2,1 @@\n+NEW\n"},
                is_direct=True,
            )
            assert (await agent.executor.wait_for(edit_job)).error is None
            assert target.read_text() == "a\nNEW\nb\n"
            bad_job = await agent.executor.submit(
                "edit",
                {"path": str(target), "diff": "@@ -99,0 +100,1 @@\n+BAD\n"},
                is_direct=True,
            )
            assert (await agent.executor.wait_for(bad_job)).error
            assert target.read_text() == "a\nNEW\nb\n"

            # ── ui.apps: a plugin-contributed tool gated on the web client ──
            # Hidden until a client says it renders kt.app; then show_app
            # (a former name of canvas) stores the document as an artifact, the client gets
            # the widget frame, an app message the tool is not waiting for
            # becomes an untrusted widget_event, and read + patch round-trip.
            await agent.add_plugin(AppsPlugin(allowed_hosts=[]))
            assert "canvas" in agent.registry.list_tools()
            assert "Full-page apps" not in agent.get_system_prompt(), "no client yet"
            web_q: asyncio.Queue = asyncio.Queue()
            web = StreamOutput("web", web_q, deque(maxlen=20), agent)
            agent.output_router.add_secondary(web)
            web.set_client_renderers({"kt.app": 1})
            assert "Full-page apps" in agent.get_system_prompt()
            former = agent.registry.current_call
            job = await agent.executor.submit(
                *former(
                    "show_app",
                    {"title": "Tip", "html": "<p id=t>10%</p>", "data": {"bill": 40}},
                ),
                is_direct=True,
            )
            shown = await agent.executor.wait_for(job)
            assert shown.error is None and shown.output.startswith("page w_")
            app_id = shown.output.split()[1]
            frame = await asyncio.wait_for(web_q.get(), 1)
            while frame.get("type") != "widget":
                frame = await asyncio.wait_for(web_q.get(), 1)
            spec = frame["payload"]["spec"]
            assert frame["surface"] == "canvas" and spec["allowed_hosts"] == []
            assert spec["data"] == {"bill": 40} and "html" not in spec
            assert list((store.artifacts_dir / "apps" / "docs").glob("*.html"))
            injected: list = []

            async def _record(event, *args, **kwargs):
                injected.append(event)
                return True

            agent.inject_event = _record
            acks: list[dict] = []
            handle_widget_msg(
                {
                    "event_id": app_id,
                    "name": "tip",
                    "data": {"pct": 15},
                    "origin": "app",
                },
                agent,
                "web",
                acks.append,
            )
            await agent.output_router.widgets.drain()
            assert acks[-1]["status"] == "accepted"
            (event,) = injected
            assert event.type == "widget_event"
            assert 'trust="untrusted"' in event.get_text_content()
            del agent.inject_event
            read_job = await agent.executor.submit(
                *former("show_app", {"read": app_id}), is_direct=True
            )
            assert "<p id=t>10%</p>" in (await agent.executor.wait_for(read_job)).output
            patch_job = await agent.executor.submit(
                *former(
                    "show_app",
                    {"update": app_id, "patch": [{"find": "10%", "replace": "15%"}]},
                ),
                is_direct=True,
            )
            assert (await agent.executor.wait_for(patch_job)).error is None
            edit_job = await agent.executor.submit(
                "canvas",
                {"action": "edit", "pearl": app_id, "version": 1, "title": "Late"},
                is_direct=True,
            )
            behind = await agent.executor.wait_for(edit_job)
            assert behind.exit_code == 1 and "15%" in behind.output
            agent.output_router.remove_secondary(web)
            assert "Full-page apps" not in agent.get_system_prompt()

            # ── ui.view: list, then propose, in one turn of the window that asked ──
            # The fake web client answers each kt.view frame through the WS
            # handler; the model's tool results carry what it reported.
            await agent.add_plugin(ViewPlugin())
            assert "adjust_view" not in agent.get_system_prompt(), "no client yet"
            view_q: asyncio.Queue = asyncio.Queue()
            view_web = StreamOutput("web", view_q, deque(maxlen=50), agent)
            agent.output_router.add_secondary(view_web)
            view_web.set_client_renderers({"kt.view": 1})
            assert "adjust_view" in agent.get_system_prompt()
            trace = {
                "id": "session.trace:web",
                "kind": "session.trace",
                "title": "Trace",
                "revision": 7,
                "state": {"errors_only": False},
                "actions": [
                    {
                        "name": "set_errors_only",
                        "title": "Errors only",
                        "args": {"value": "boolean"},
                    }
                ],
            }
            answers = iter(
                [
                    ("views", {"views": [trace]}),
                    (
                        "result",
                        {
                            "outcome": "applied",
                            "state": {"errors_only": True},
                            "revision": 8,
                        },
                    ),
                ]
            )
            view_specs: list[dict] = []
            view_ids: list[str] = []
            view_acks: list[dict] = []

            async def _view_client():
                while True:
                    frame = await view_q.get()
                    payload = frame.get("payload") or {}
                    if frame.get("type") != "widget" or frame.get("update_target"):
                        continue
                    if payload.get("renderer") != "kt.view":
                        continue
                    view_specs.append(payload["spec"])
                    view_ids.append(frame["event_id"])
                    name, data = next(answers)
                    handle_widget_msg(
                        {"event_id": frame["event_id"], "name": name, "data": data},
                        agent,
                        "web",
                        view_acks.append,
                    )

            client_task = asyncio.create_task(_view_client())
            activities_before = len(agent._recorder.activities_of_type("widget"))
            try:
                ran = await agent.inject_input(
                    "show only errors here", source="web", pending_id="web-view-1"
                )
            finally:
                client_task.cancel()
                await asyncio.gather(client_task, return_exceptions=True)
            assert ran is True
            assert [s["op"] for s in view_specs] == ["list", "propose"]
            assert all(s["inputs"] == ["web-view-1"] for s in view_specs)
            assert view_specs[1]["args"] == {"value": True}
            assert view_specs[1]["revision"] == 7
            assert [a["status"] for a in view_acks] == ["accepted", "accepted"]
            results = [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
                if "adjust_view" in m.get_text_content()
            ]
            listed = next(r for r in results if "Views in the user's window" in r)
            assert '"session.trace:web"' in listed and "revision 7" in listed
            applied = next(r for r in results if "applied: the user applied" in r)
            assert "revision 8" in applied and '{"errors_only": true}' in applied
            last = agent.controller.conversation.get_last_assistant_message()
            assert last.get_text_content() == "errors only is on"
            fallbacks = agent._recorder.activities_of_type("widget")[activities_before:]
            assert [a.detail for a in fallbacks] == [
                "Proposed a view change (apply it in the web UI)"
            ], "the listing prints nothing on a terminal"
            widgets = agent.output_router.widgets
            assert all(widgets.find(wid).closed for wid in view_ids)
            agent.output_router.remove_secondary(view_web)
            assert "adjust_view" not in agent.get_system_prompt()
        finally:
            await agent.stop()
            store.close()

    async def test_web_search_backend_switch_executes_and_resumes(
        self, make_agent, monkeypatch, tmp_path
    ):
        """Ordinary tool options switch DeepSeek live and persist by session."""
        capture = []
        monkeypatch.setattr(web_missing, "has_api_key", lambda provider: True)
        monkeypatch.setattr(web_search, "get_api_key", lambda provider: "ds-secret")
        monkeypatch.setattr(
            web_search.httpx,
            "AsyncClient",
            lambda **kwargs: _DeepSeekClient(capture),
        )
        store = SessionStore(str(tmp_path / "modules.kohakutr"))
        store.init_meta(
            session_id="modules",
            config_type="agent",
            config_path="test",
            pwd=str(tmp_path),
            agents=["modules_agent"],
        )
        agent = make_agent(
            script=[
                ScriptEntry(
                    "[/web_search]@@query=kt search\n@@need_content=false\n[web_search/]",
                    match="search now",
                ),
                ScriptEntry("search complete", match="Grounded answer"),
            ]
        )
        tool = WebSearchTool()
        agent.registry.register_tool(tool)
        agent.executor.register_tool(tool)
        agent.attach_session_store(store)
        command = agent.list_user_commands()["module"]

        changed = await command.execute(
            "set web_search backend deepseek", agent._user_command_context
        )
        assert changed.success
        assert tool.backend == "deepseek"
        research = SubAgent(
            config=SubAgentConfig(name="research", tools=["web_search", "web_fetch"]),
            parent_registry=agent.registry,
            llm=agent.llm,
            agent_path=tmp_path,
        )
        assert research.registry.get_tool("web_search") is tool
        assert research.registry.get_tool("web_search").backend == "deepseek"

        await agent.start()
        try:
            await agent._process_event(create_user_input_event("search now"))
            assert capture
            assert capture[0][1]["model"] == "deepseek-v4-pro"
            assert "ds-secret" not in repr(capture[0][1])
        finally:
            await agent.stop()

        search_result = next(
            event
            for event in store.get_events("modules_agent")
            if event["type"] == "tool_result"
            and event["call_id"].startswith("web_search_")
        )
        assert search_result["tool_metadata"]["backend"] == "deepseek"
        assert search_result["tool_metadata"]["citation_status"] == "verified"
        assert search_result["tool_metadata"]["annotation_count"] == 1
        assert search_result["tool_metadata"]["verified_sources"] == [
            {"title": "Source", "url": "https://example.com/source"}
        ]
        assert "ds-secret" not in repr(search_result)

        resumed = make_agent(script=["ok"])
        resumed_tool = WebSearchTool()
        resumed.registry.register_tool(resumed_tool)
        resumed.executor.register_tool(resumed_tool)
        resumed.attach_session_store(store)
        assert resumed_tool.backend == "deepseek"

        resumed_command = resumed.list_user_commands()["module"]
        reset = await resumed_command.execute(
            "reset web_search", resumed._user_command_context
        )
        assert reset.success
        assert resumed_tool.backend == "duckduckgo"

        monkeypatch.setattr(deepseek_web, "get_api_key", lambda provider: "ds-secret")
        monkeypatch.setattr(web_missing, "has_api_key", lambda provider: True)
        resumed_fetch = WebFetchTool()
        resumed.registry.register_tool(resumed_fetch)
        resumed.executor.register_tool(resumed_fetch)
        changed = await resumed_command.execute(
            "set web_search backend deepseek_api", resumed._user_command_context
        )
        assert changed.success
        resumed.tool_options.set(
            "web_search",
            {
                "need_content": True,
                "localization": "203.0.113.1",
                "deepseek_model": "deepseek-v4-flash",
            },
        )
        changed = await resumed_command.execute(
            "set web_fetch backend deepseek", resumed._user_command_context
        )
        assert changed.success

        direct = make_agent(
            script=[
                ScriptEntry(
                    "[/web_search]@@query=direct search\n@@max_results=2\n@@need_content=false\n[web_search/]",
                    match="search direct",
                ),
                ScriptEntry(
                    "[/web_fetch]@@url=https://example.com/source\n@@max_length=12\n[web_fetch/]",
                    match="Direct summary",
                ),
                ScriptEntry("Direct workflow complete", match="[truncated]"),
            ]
        )
        direct_search, direct_fetch = WebSearchTool(), WebFetchTool()
        for item in (direct_search, direct_fetch):
            direct.registry.register_tool(item)
            direct.executor.register_tool(item)
        direct.attach_session_store(store)
        assert direct_search.backend == "deepseek_api"
        assert direct_search.deepseek_model == "deepseek-flash"
        assert direct_search.need_content is True
        assert direct_search.localization == "203.0.113.1"
        assert direct_fetch.backend == "deepseek"
        await direct.start()
        try:
            await direct._process_event(create_user_input_event("search direct"))
        finally:
            await direct.stop()
        assert capture[-2] == (
            "https://api.deepseek.com/v1/tools/search",
            {
                "query": "direct search",
                "count": 2,
                "need_content": False,
                "localization": "203.0.113.1",
            },
        )
        assert capture[-1] == (
            "https://api.deepseek.com/v1/tools/fetch",
            {"url": "https://example.com/source"},
        )
        direct_events = [
            e for e in store.get_events("modules_agent") if e["type"] == "tool_result"
        ]
        assert direct_events[-2]["tool_metadata"]["backend"] == "deepseek_api"
        assert direct_events[-2]["tool_metadata"]["citation_status"] == "search_results"
        assert direct_events[-1]["tool_metadata"]["title"] == "Direct page"
        assert "ds-secret" not in repr(direct_events)
        direct.tool_options.set("web_search", {})
        direct.tool_options.set("web_fetch", {})
        assert direct_search.backend == "duckduckgo"
        assert direct_fetch.backend == "auto"
        store.close()

    async def test_drive_tools_injected_and_execute_through_engine(
        self, llm_box, tmp_path
    ):
        """tool protocol — a Drive-enabled Terrarium injects the self-service
        Drive tools onto every creature (and ``group_drive`` onto privileged
        ones), and executing them drives the real per-graph DriveManager.

        This is the real-Agent + real-engine + injection + execution path the
        _FakeAgent unit tests can't cover end-to-end (design §9.3).
        """
        from kohakuterrarium.modules.tool.base import ToolContext
        from kohakuterrarium.terrarium.drive.config import (
            DriveRuntimeConfig,
            default_registrations,
        )
        from kohakuterrarium.terrarium.drive.tools.self_service import (
            SELF_SERVICE_TOOL_NAMES,
        )
        from kohakuterrarium.terrarium.engine.engine import Terrarium

        llm_box.set(["ok"] * 8)

        def _cfg(name: str) -> AgentConfig:
            return AgentConfig(
                name=name,
                model="gpt-4",
                provider="openai",
                api_key_env="",
                system_prompt="drive test agent",
                include_hints_in_prompt=False,
                agent_path=tmp_path,
                input=InputConfig(type="none"),
                output=OutputConfig(type="none"),
            )

        engine = Terrarium(
            pwd=str(tmp_path),
            drive_config=DriveRuntimeConfig(enabled=True),
            drive_registrations=default_registrations(),
        )
        async with engine:
            root = await engine.add_creature(
                _cfg("drive_root"), is_privileged=True, start=False
            )
            worker = await engine.add_creature(
                _cfg("drive_worker"),
                graph=root.graph_id,
                is_privileged=False,
                start=False,
            )
            root_agent = engine.get_creature(root.creature_id).agent
            worker_agent = engine.get_creature(worker.creature_id).agent

            # Injection: self-service on both; group_drive only on the privileged.
            for name in SELF_SERVICE_TOOL_NAMES:
                assert name in root_agent.registry.list_tools()
                assert name in worker_agent.registry.list_tools()
            assert "group_drive" in root_agent.registry.list_tools()
            assert "group_drive" not in worker_agent.registry.list_tools()

            def _ctx(creature):
                return ToolContext(
                    agent_name=creature.name,
                    creature_id=creature.creature_id,
                    session=None,
                    working_dir=tmp_path,
                    environment=engine._environments[creature.graph_id],
                )

            # Self-service create is forced caller-owned.
            self_res = await root_agent.registry.get_tool("drive_create")._execute(
                {"title": "self drive"}, context=_ctx(root)
            )
            assert self_res.error is None, self_res.error
            assert self_res.metadata["drive"]["owner"] == f"creature:{root.creature_id}"
            assert self_res.output.startswith("Drive generic-")
            assert not self_res.output.lstrip().startswith("{")

            # Privileged group_drive creates a graph-owned drive and lists it.
            grp = root_agent.registry.get_tool("group_drive")
            created = await grp._execute(
                {"action": "create", "title": "graph drive", "assignee": worker.name},
                context=_ctx(root),
            )
            assert created.error is None, created.error
            body = created.metadata["drive"]
            assert body["scope_type"] == "graph"
            assert body["assignee"] == worker.creature_id

            listed = await grp._execute({"action": "list"}, context=_ctx(root))
            assert not created.output.lstrip().startswith("{")
            ids = {d["drive_id"] for d in listed.metadata["drive"]["drives"]}
            assert body["drive_id"] in ids

    async def test_goal_plugin_contributes_command_over_drive(self, llm_box, tmp_path):
        """user_command + plugin protocols — the built-in GoalPlugin contributes
        ``/goal`` into a creature's live command registry, and the command drives
        real Goal Drives over the generic Drive service.

        Full workflow: use a plain default Terrarium → verify automatic Goal
        registration, plugin, command, and tools → ``/goal set`` through the live
        command → the drive_ready turn settles → ``/goal complete`` → verify the
        repository → disable the plugin → ``/goal`` disappears while the Drive +
        registration remain. Only the LLM is scripted."""
        import asyncio

        from kohakuterrarium.modules.user_command.base import UserCommandContext
        from kohakuterrarium.terrarium.drive.models import ActorRef, DriveStatus
        from kohakuterrarium.terrarium.engine.engine import Terrarium
        from kohakuterrarium.terrarium.service.service import LocalTerrariumService

        alice = ActorRef("user", "alice")

        llm_box.set(["working on it"] * 16)

        cfg = AgentConfig(
            name="goal_worker",
            model="gpt-4",
            provider="openai",
            api_key_env="",
            system_prompt="goal worker",
            include_hints_in_prompt=False,
            agent_path=tmp_path,
            input=InputConfig(type="none"),
            output=OutputConfig(type="none"),
        )
        engine = Terrarium(pwd=str(tmp_path))
        async with engine:
            worker = await engine.add_creature(cfg, creature_id="goal_worker")
            agent = engine.get_creature(worker.creature_id).agent
            service = LocalTerrariumService(engine)

            assert "goal" in agent.list_user_commands()
            assert "durable Goal" in agent._controller_config.system_prompt
            assert {
                "drive_create",
                "drive_status",
                "drive_update",
                "drive_report",
                "drive_transition",
            }.issubset(agent.registry.list_tools())
            assert {
                registration["kind"]
                for registration in await service.list_drive_registrations()
            } == {
                "generic",
                "goal",
            }

            extra = {
                "service": service,
                "creature_id": worker.creature_id,
                "principal": "user:alice",
                # Trusted console: graph-authority verbs (/goal set) require the
                # explicit operator bit now that it defaults off (R1-21).
                "is_operator": True,
            }
            cmd = agent.list_user_commands()["goal"]

            # /goal set through the resolved command object. It immediately
            # wakes the assigned creature once; autonomy defaults to manual.
            set_res = await cmd.execute(
                "set Fix the auth race",
                UserCommandContext(agent=agent, extra=dict(extra)),
            )
            assert set_res.success, set_res.error
            drives = await service.list_drives(
                actor=alice,
                assignee_creature_id=worker.creature_id,
                kinds=frozenset({"goal"}),
                is_privileged=True,
            )
            assert len(drives) == 1
            drive_id = drives[0].record.drive_id
            assert drives[0].record.owner.format() == "user:alice"
            assert drives[0].record.spec["autonomy"] == "manual"

            # The drive_ready delivered and settled as an ordinary turn.
            for _ in range(200):
                deliveries = await service.list_drive_deliveries(drive_id)
                if any(d.state == "acknowledged" for d in deliveries):
                    break
                await asyncio.sleep(0.03)
            deliveries = await service.list_drive_deliveries(drive_id)
            assert any(d.state in ("admitted", "acknowledged") for d in deliveries), [
                d.state for d in deliveries
            ]

            # /goal complete: user-authoritative completion (self_propose).
            comp = await cmd.execute(
                f"complete {drive_id}",
                UserCommandContext(agent=agent, extra=dict(extra)),
            )
            assert comp.success, comp.error
            final = await service.get_drive(drive_id, actor=alice, is_privileged=True)
            assert final.record.status is DriveStatus.COMPLETED

            # Runtime-driven continuation: a continue_when_ready goal with a
            # turn budget re-arms itself across settlements (no manual
            # update/wake) until the budget stops it — and never completes.
            from kohakuterrarium.terrarium.drive.goal import build_goal_spec
            from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest

            cont = await service.create_drive(
                CreateDriveRequest(
                    kind="goal",
                    title="Keep the tests green",
                    scope_type="graph",
                    scope_id=worker.graph_id,
                    owner=alice,
                    owner_scope="actor",
                    created_by=alice,
                    spec=build_goal_spec(
                        "Keep the tests green",
                        autonomy="continue_when_ready",
                        budgets={"max_turns": 2},
                    ),
                    assignee_creature_id=worker.creature_id,
                ),
                graph_id=worker.graph_id,
                actor=alice,
                operator=True,
            )
            cont_id = cont.record.drive_id

            async def _cont_acked() -> list:
                deliveries = await service.list_drive_deliveries(cont_id)
                return [d for d in deliveries if d.state == "acknowledged"]

            for _ in range(300):
                if len(await _cont_acked()) >= 2:
                    break
                await asyncio.sleep(0.03)
            acked = await _cont_acked()
            # Exactly the budgeted number of turns; the budget stops the next.
            assert len(acked) == 2, [
                d.state for d in await service.list_drive_deliveries(cont_id)
            ]
            cont_final = await service.get_drive(
                cont_id, actor=alice, is_privileged=True
            )
            assert cont_final.record.status is DriveStatus.ACTIVE  # never completed

            # Disabling the plugin removes /goal AND its prompt prose together
            # (R1-23), but leaves the Drive + registration intact.
            agent.plugins.disable("goal")
            assert "goal" not in agent.list_user_commands()
            assert "durable Goal" not in agent._controller_config.system_prompt
            still = await service.get_drive(drive_id, actor=alice, is_privileged=True)
            assert still is not None
            # The goal registration is still enabled: a new goal is creatable.
            assert any(
                r["kind"] == "goal" for r in await service.list_drive_registrations()
            )

    async def test_persistent_mode_keeps_the_agent_on_its_task(
        self, make_agent, tmp_path
    ):
        """plugin + user_command + tool + turn protocols: the default-on
        ``persistent`` plugin carries a task across turns once the user
        switches the mode on.

        Full workflow: fresh agent, mode off, no prompt section and no
        ``wake_later`` → ``/persistent on`` adds both → the model schedules a
        wake and ends its turn → the wake opens a turn carrying the runtime
        hint → that turn ends with nothing pending, so the agent is asked
        once whether it is finished → it says so and nothing else runs →
        an interrupted turn pauses a pending wake until the user's next
        message → the agent stops with a wake pending and a second agent
        attaches the same session after it started: the mode comes back and
        the overdue wake fires → ``/persistent off`` removes the section and
        the tool. Only the LLM is scripted."""
        agent = make_agent(
            script=[
                ScriptEntry(
                    "[/wake_later]@@seconds=600\n@@note=check the build\n"
                    "[wake_later/]",
                    match="ship the release",
                ),
                ScriptEntry("waiting for the build", match="Wake scheduled for"),
                ScriptEntry("build is green", match="a wake you scheduled is due"),
                ScriptEntry("Finished: shipped.", match="say so in one line"),
                ScriptEntry(
                    "[/wake_later]@@seconds=600\n@@note=second look\n[wake_later/]",
                    match="one more pass",
                ),
                ScriptEntry(
                    "thinking slowly", match="Wake scheduled for", delay_per_chunk=5
                ),
                ScriptEntry("back on it", match="carry on"),
                ScriptEntry("second look done", match="second look"),
                ScriptEntry("Finished again.", match="say so in one line"),
                ScriptEntry(
                    "[/wake_later]@@seconds=1.5\n@@note=after the restart\n"
                    "[wake_later/]",
                    match="before you go",
                ),
                ScriptEntry("see you after the restart", match="Wake scheduled for"),
            ]
        )
        store = SessionStore(str(tmp_path / "persistent.kohakutr"))
        agent.attach_session_store(store)
        await agent.start()
        try:
            plugin = agent.plugins.get_plugin("persistent")
            assert agent.plugins.is_enabled("persistent") is True
            assert plugin.state.on is False
            assert "## Persistent mode" not in agent.get_system_prompt()
            assert "wake_later" not in agent.get_system_prompt()

            turns: list = []
            ended = asyncio.Event()
            original_end = plugin.on_turn_end

            async def _watch(event, interrupted):
                await original_end(event, interrupted)
                turns.append((event, interrupted))
                ended.set()

            plugin.on_turn_end = _watch

            async def _turn_end():
                await asyncio.wait_for(ended.wait(), timeout=10)
                ended.clear()
                return turns[-1]

            async def _wakes_are_due():
                for wake in plugin.state.wakes:
                    wake.due = time.time()
                # The scheduler looks again when a session is attached.
                await plugin.on_session_attach()

            await agent.inject_input("/persistent on")
            assert plugin.state.on is True and agent.llm.call_count == 0
            prompt = agent.get_system_prompt()
            assert INSTRUCTIONS in prompt and "wake_later" in prompt

            await agent.inject_input("ship the release")
            first, interrupted = await _turn_end()
            assert first.type == EventType.USER_INPUT and interrupted is False

            await _wakes_are_due()
            woke, _ = await _turn_end()
            assert woke.context[WAKE_CONTEXT_KEY] == "wake"
            assert '"check the build"' in woke.content
            assert "In persistent mode for: " in woke.content
            assert "Pending wakes: none" in woke.content

            asked, _ = await _turn_end()
            assert asked.context[WAKE_CONTEXT_KEY] == "confirm"
            last = agent.controller.conversation.get_last_assistant_message()
            assert last.get_text_content() == "Finished: shipped."
            settled = agent.llm.call_count
            await asyncio.sleep(0.3)
            assert agent.llm.call_count == settled == 4
            assert plugin.state.check_kind == "" and plugin.state.wakes == []

            # An interrupted turn pauses its wake until the user returns, also one
            # that went off during the turn and waits behind the slow reply.
            running = asyncio.create_task(agent.inject_input("one more pass"))
            for _ in range(1000):
                if agent.llm.call_count == settled + 2:
                    break
                await asyncio.sleep(0.01)
            assert agent.llm.call_count == settled + 2
            await _wakes_are_due()
            for _ in range(1000):
                if agent.has_pending_mid_turn_inputs:
                    break
                await asyncio.sleep(0.01)
            assert agent.has_pending_mid_turn_inputs
            agent.interrupt()
            _, interrupted = await _turn_end()
            await running
            assert interrupted is True and plugin.state.paused is True
            paused_at = agent.llm.call_count
            await asyncio.sleep(0.3)
            assert agent.llm.call_count == paused_at
            assert [wake.note for wake in plugin.state.wakes] == ["second look"]

            # The overdue wake is queued at once, so this turn takes it too.
            await agent.inject_input("carry on")
            back, _ = await _turn_end()
            assert back.content == "carry on" and plugin.state.paused is False
            assert 'overdue): "second look"' in str(agent.llm.call_log[-1])
            again, _ = await _turn_end()
            assert again.context[WAKE_CONTEXT_KEY] == "confirm"

            await agent.inject_input("before you go")
            await _turn_end()
            [wake] = plugin.state.wakes
            assert wake.note == "after the restart"
        finally:
            await agent.stop()
        await asyncio.sleep(max(0, wake.due - time.time()))

        resumed = make_agent(
            script=[
                ScriptEntry("restart went fine", match="after the restart"),
                ScriptEntry("Finished for good.", match="say so in one line"),
            ]
        )
        await resumed.start()
        try:
            plugin = resumed.plugins.get_plugin("persistent")
            assert plugin.state.on is False
            assert "## Persistent mode" not in resumed.get_system_prompt()
            woken: list = []
            done = asyncio.Event()
            original_end = plugin.on_turn_end

            async def _watch_resumed(event, interrupted):
                await original_end(event, interrupted)
                woken.append(event)
                done.set()

            plugin.on_turn_end = _watch_resumed
            resumed.attach_session_store(store)
            await resumed._session_attach_notice
            assert INSTRUCTIONS in resumed.get_system_prompt()
            assert plugin.state.on is True

            await asyncio.wait_for(done.wait(), timeout=10)
            assert woken[0].context[WAKE_CONTEXT_KEY] == "wake"
            assert 'overdue): "after the restart"' in woken[0].content
            done.clear()
            await asyncio.wait_for(done.wait(), timeout=10)
            assert woken[1].context[WAKE_CONTEXT_KEY] == "confirm"

            await resumed.inject_input("/persistent off")
            assert plugin.state.on is False
            assert "## Persistent mode" not in resumed.get_system_prompt()
            assert "wake_later" not in resumed.get_system_prompt()
            quiet = resumed.llm.call_count
            await asyncio.sleep(0.2)
            assert resumed.llm.call_count == quiet
        finally:
            await resumed.stop()
            store.close()

    async def test_ui_declarative_plugin_teaches_inline_ui(self, make_agent):
        """plugin + prompt + output protocols — the built-in ``ui.declarative``
        plugin teaches inline ``<ui>`` components, and only while a client
        that draws ``kt.ui`` is attached.

        Full workflow: enable the plugin → no client, no part → a web client
        says hello → the inline part of ``## Presenting your answer`` appears
        (with the ``canvas`` part once ``ui.apps`` is on and the client
        draws ``kt.app``) → the
        model replies with valid and broken blocks → the next request
        carries repair guidance → corrected accordions validate without
        another note →
        the client leaves and the section is gone → a Rich CLI output brings
        it back without the ``canvas`` pointer. Only the LLM is scripted."""
        good = (
            '<ui title="Split">\n<state total={120} people={3}/>\n'
            "<let each={total / people}/>\n"
            '<number label="People" bind="people"/>\n'
            '<stat label="Each">{fmt(each, 2)}</stat>\n</ui>'
        )
        broken = '<ui><stat label="Each"/><slider bind="ghost"/></ui>'
        accordion = (
            '<ui title="Example"><accordion items={[{title:"One",content:"First"},'
            '{title:"Two",content:"Second"}]}/></ui>'
        )
        corrected = (
            '<ui><accordion title="One"><text>First</text></accordion>'
            '<accordion title="Two"><text>Second</text></accordion></ui>'
        )
        reply = (
            f"Here you go:\n\n{good}\n\nAnd a second view:\n{broken}\n"
            f"\nDetails:\n{accordion}\n"
        )
        agent = make_agent(
            script=[
                ScriptEntry(reply, match="split the bill"),
                ScriptEntry(corrected, match="and now"),
                ScriptEntry("plain answer", match="thanks"),
            ]
        )
        await agent.start()
        try:
            await agent.add_plugin(UiDeclarativePlugin())
            assert "### Inline components" not in agent.get_system_prompt()

            frames: asyncio.Queue = asyncio.Queue()
            web = StreamOutput("modules_agent", frames, deque(maxlen=50), agent)
            agent.output_router.add_secondary(web)
            web.set_client_renderers({"kt.ui": 1})
            prompt = agent.get_system_prompt()
            assert (
                "## Presenting your answer" in prompt
                and "### Inline components" in prompt
            )
            assert (
                "- `chart`: kind*: bar|stacked|line|area|pie|scatter|radar|heatmap|gauge"
                in prompt
            )
            assert "`canvas`" not in prompt
            # Rare components are named once; ``info("ui:<name>")`` has them.
            assert "call `info` with `ui:<name>`" in prompt
            assert "`quiz`" in prompt and "- `quiz`:" not in prompt

            await agent.add_plugin(AppsPlugin())
            web.set_client_renderers({"kt.ui": 1, "kt.app": 1})
            prompt = agent.get_system_prompt()
            assert "When inline UI is not enough, use `canvas`: a full page" in prompt
            assert "stays inline as `html`" in prompt
            assert "→ `html` (a sandboxed frame" in prompt

            await agent._process_event(create_user_input_event("split the bill"))
            last = agent.controller.conversation.get_last_assistant_message()
            assert '<stat label="Each">' in last.get_text_content()

            await agent._process_event(create_user_input_event("and now?"))
            request = " ".join(str(m.get("content")) for m in agent.llm.call_log[-1])
            assert "[inline UI]" in request and "- block 2:" in request
            assert "root.children[0].value: is required" in request
            assert "'ghost' is not a key of 'state'" in request
            assert "- block 3:" in request
            assert "root.items: unknown prop for accordion" in request
            assert "root.title: is required" in request
            repair = request.split("[inline UI]", 1)[1]
            assert (
                "- `accordion`: title*: text; open: bool; date: text; children"
                in repair
            )
            assert "<text>" in repair and "</accordion>" in repair
            assert "- `chart`" not in repair and "- `number`" not in repair
            assert "- block 1:" not in request
            last = agent.controller.conversation.get_last_assistant_message()
            assert last.get_text_content() == corrected
            root = check_block(last.get_text_content()).spec["root"]
            assert [
                (node["title"], node["children"][0]["value"])
                for node in root["children"]
            ] == [("One", "First"), ("Two", "Second")]
            stored = " ".join(
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
            )
            assert "[inline UI]" not in stored, "the note is not kept in history"

            await agent._process_event(create_user_input_event("thanks"))
            request = " ".join(str(m.get("content")) for m in agent.llm.call_log[-1])
            assert "[inline UI]" not in request, "one note per failing reply"
            assert agent.llm.call_count == 3

            agent.output_router.remove_secondary(web)
            assert "### Inline components" not in agent.get_system_prompt()

            previous = agent.output_router.default_output
            agent.output_router.default_output = RichCLIOutput(_TerminalApp())
            prompt = agent.get_system_prompt()
            assert (
                "## Presenting your answer" in prompt
                and "### Inline components" in prompt
            )
            assert (
                "When inline UI is not enough" not in prompt
                and "`canvas`" not in prompt
            )
            # The terminal runs no app frames, so the ``html`` component is not taught.
            assert "→ `html`" not in prompt and "`html`" not in prompt

            agent.plugins.disable("ui.declarative")
            assert "### Inline components" not in agent.get_system_prompt()
            agent.plugins.enable("ui.declarative")
            assert "### Inline components" in agent.get_system_prompt()

            agent.output_router.default_output = previous
            assert "### Inline components" not in agent.get_system_prompt()
        finally:
            await agent.stop()

    async def test_a_plugin_with_a_model_and_a_file_of_its_own(
        self, tmp_path, monkeypatch
    ):
        """plugin context — an installed plugin reads the conversation, asks a
        model of its own and keeps a file per project and account.

        Full workflow, with the ``turn_journal`` example as the plugin: two
        accounts run the same creature in a checkout and in its worktree → the
        creature works with a tool, and another creature writes to it → every
        turn becomes one line, written by the provider's small model → its
        tokens are in the session totals under the plugin's role, and not in
        the creature's own figure → the creature is renamed, the session is
        saved and resumed, and the journal goes on in the same file → an
        edited message leaves the conversation."""
        tree = Tree(tmp_path / "project")
        tree.commit(**{"a.txt": "TOOL OUTPUT"})
        side = tmp_path / "side"
        tree.git("worktree", "add", "-q", "-b", "side", str(side))
        folder = tmp_path / "creature"
        (folder / "plugins").mkdir(parents=True)
        example = Path(__file__).parents[2] / "examples/plugins/turn_journal.py"
        shutil.copy(example, folder / "plugins")
        (folder / "config.yaml").write_text(JOURNAL_CREATURE, encoding="utf-8")
        used = []

        def small_model(selector):
            used.append(selector)
            line = f"line {len(used)}"
            usage = {"prompt_tokens": 40, "completion_tokens": 2, "total_tokens": 42}
            return ScriptedLLM([ScriptEntry(line, usage=usage)])

        monkeypatch.setattr(_agent_model, "create_llm_from_profile_name", small_model)

        def big_model(config, llm=None):
            llm = ScriptedLLM(
                [
                    ScriptEntry("[/read]@@path=a.txt\n[read/]", match="read the file"),
                    ScriptEntry("I read it.", match="TOOL OUTPUT"),
                    ScriptEntry("Noted."),
                ]
            )
            llm._model_identity = ModelIdentity(
                provider="anthropic", preset="claude-opus-5.6", model="claude-opus-5-6"
            )
            return llm

        monkeypatch.setattr(_agent_init, "create_llm_provider", big_model)

        async def written(plugin):
            await asyncio.wait_for(plugin._writing, timeout=10)
            return plugin.journal().read_text(encoding="utf-8")

        journals = []
        for account, place in (("1", tree.root), ("2", side)):
            data = tmp_path / "users" / account
            engine = Terrarium(session_dir=str(data / "sessions"), data_dir=str(data))
            async with engine:
                ann = await engine.add_creature(str(folder), pwd=str(place), name="ann")
                bob = await engine.add_creature(
                    str(folder), pwd=str(place), name="bob", graph=ann.graph_id
                )
                plugin = ann.agent.plugins.get_plugin("turn_journal")
                context = plugin._ctx
                info = context.creature
                assert (info.name, info.working_dir) == ("ann", place)
                assert info.config_ref == str(folder)

                await ann.agent.inject_input("read the file", source="web")
                assert (await written(plugin)).count("- line") == 1
                journals.append(plugin.journal())
                records = await context.conversation()
                assert [(r.kind, r.sender, r.name, r.text) for r in records] == [
                    ("message", "user", "", "read the file"),
                    ("tool", "creature", "read", "a.txt"),
                    ("message", "creature", "", "I read it."),
                ]
                assert records[0].source == "chat"

                report = "the tests are green, " * 40 + "all of them"
                deliver_direct(bob, ann, report, "group_send")
                async with asyncio.timeout(10):
                    while len(records) < 5:
                        await asyncio.sleep(0.01)
                        records = await context.conversation()
                assert [r.sender for r in records[3:]] == ["bob", "creature"]
                assert report in records[3].text
                # The answer is in the conversation before the turn has ended.
                await wait_until(
                    lambda: plugin.journal().read_text("utf-8").count("- line") == 2,
                    timeout=10,
                )

                totals = ann.agent.session_store.token_usage(
                    "ann", include_subagents=True
                )
                own = [
                    usage["total_tokens"]
                    for path, usage in totals["subagents"].items()
                    if ":journal:" in path
                ]
                assert own == [42, 42]
                assert totals["total_tokens"] == 0
                rename_creature(engine, ann, "Anna")
                await _checkpoint.checkpoint(engine, ann.graph_id)
                path = ann.agent.session_store.path
        assert set(used) == {"anthropic/claude-haiku-5.5"}
        first, second = journals
        assert first != second
        assert first.relative_to(tmp_path / "users" / "1") == second.relative_to(
            tmp_path / "users" / "2"
        )

        engine = Terrarium(
            session_dir=str(data / "sessions"), data_dir=str(tmp_path / "users" / "2")
        )
        async with engine:
            graph = await engine.adopt_session(path)
            members = [c for c in engine.list_creatures() if c.graph_id == graph]
            anna = next(c for c in members if c.name == "Anna")
            plugin = anna.agent.plugins.get_plugin("turn_journal")
            assert plugin._ctx.creature.name == "ann"
            assert plugin.journal() == second
            before = await plugin._ctx.conversation()
            assert before[0].source == "chat"
            await anna.agent.inject_input("thanks", source="cli")
            assert (await written(plugin)).count("- line") == 3

            index = anna.agent.controller.conversation.find_last_user_index()
            assert await anna.agent.edit_and_rerun(index, "thank you")
            texts = [r.text for r in await plugin._ctx.conversation()]
            assert "thank you" in texts and "thanks" not in texts
            edited = (await plugin._ctx.conversation())[-2]
            assert (edited.text, edited.source) == ("thank you", "cli")
