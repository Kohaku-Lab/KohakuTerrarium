"""Unit tests for :mod:`kohakuterrarium.bootstrap.agent_init`.

``AgentInitMixin`` is a bag of ``_init_*`` / ``_create_*`` methods that
read ``self.<attr>`` and mutate ``self.<other>``. Each test builds a
minimal stand-in ``self`` (a ``SimpleNamespace`` carrying just the
attributes the method under test touches), invokes the unbound mixin
method against it, and asserts the resulting state mutation — the
documented contract of that method.
"""

from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.bootstrap.agent_init import AgentInitMixin
from kohakuterrarium.modules.plugin.base import BasePlugin, ToolVisibility
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.conversation.context_snapshot import ContextSnapshot
from kohakuterrarium.core.jobs.executor import Executor
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.session import Session
from kohakuterrarium.parsing.format import BRACKET_FORMAT, XML_FORMAT
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.testing.output import OutputRecorder

pytestmark = pytest.mark.usefixtures("native_image_gen")


class _FakeLLM:
    """Minimal LLM stand-in carrying the provider-identity attributes
    ``_drop_unsupported_provider_native_tools`` / ``_auto_inject`` read."""

    def __init__(self, provider_name="", native_tools=frozenset()):
        self.provider_name = provider_name
        self.provider_native_tools = native_tools
        self.model = "fake-model"


class _FakeAgent(AgentInitMixin):
    """Real ``AgentInitMixin`` subclass so cross-method calls resolve.

    Tests assign just the attributes the method under test reads; the
    mixin methods themselves are exercised unchanged.
    """

    def __init__(self, **attrs):
        for key, value in attrs.items():
            setattr(self, key, value)

    def capture_context(self) -> ContextSnapshot:
        return ContextSnapshot.from_dict({"messages": [], "provenance": {}})


# ── _drop_unsupported_provider_native_tools ─────────────────────


class TestDropUnsupportedProviderNativeTools:
    def test_drops_native_tool_unsupported_by_active_provider(self):
        registry = Registry()
        # image_gen is provider-native, supported only by 'codex'.
        registry.register_tool(get_builtin_tool("image_gen"))
        registry.register_tool(get_builtin_tool("bash"))
        fake = SimpleNamespace(registry=registry, llm=_FakeLLM(provider_name="openai"))
        AgentInitMixin._drop_unsupported_provider_native_tools(fake)
        # image_gen dropped (openai not in its provider_support); bash kept.
        assert "image_gen" not in registry.list_tools()
        assert "bash" in registry.list_tools()

    def test_keeps_native_tool_when_provider_supported(self):
        registry = Registry()
        registry.register_tool(get_builtin_tool("image_gen"))
        fake = SimpleNamespace(registry=registry, llm=_FakeLLM(provider_name="codex"))
        AgentInitMixin._drop_unsupported_provider_native_tools(fake)
        # codex IS in image_gen.provider_support → tool stays.
        assert "image_gen" in registry.list_tools()

    def test_non_native_tools_untouched_when_no_provider(self):
        registry = Registry()
        registry.register_tool(get_builtin_tool("bash"))
        fake = SimpleNamespace(registry=registry, llm=None)
        AgentInitMixin._drop_unsupported_provider_native_tools(fake)
        assert "bash" in registry.list_tools()


# ── _auto_inject_provider_native_tools ──────────────────────────


class TestAutoInjectProviderNativeTools:
    def test_injects_advertised_native_tool(self):
        registry = Registry()
        fake = SimpleNamespace(
            registry=registry,
            llm=_FakeLLM(provider_name="codex", native_tools=frozenset(["image_gen"])),
            config=AgentConfig(name="a"),
        )
        AgentInitMixin._auto_inject_provider_native_tools(fake)
        # The provider advertises image_gen → it's auto-registered.
        assert "image_gen" in registry.list_tools()

    def test_grok_media_tools_are_auto_injected_as_local_tools(self):
        registry = Registry()
        fake = SimpleNamespace(
            registry=registry,
            llm=_FakeLLM(
                provider_name="grok-subscription",
                native_tools=frozenset(["grok_image_gen", "video_gen"]),
            ),
            config=AgentConfig(name="a"),
        )

        AgentInitMixin._auto_inject_provider_native_tools(fake)

        assert set(registry.list_tools()) == {"grok_image_gen", "video_gen"}
        assert all(
            not registry.get_tool(name).is_provider_native
            for name in registry.list_tools()
        )

    def test_disabled_tool_not_injected(self):
        registry = Registry()
        fake = SimpleNamespace(
            registry=registry,
            llm=_FakeLLM(native_tools=frozenset(["image_gen"])),
            config=AgentConfig(name="a", disable_provider_tools=["image_gen"]),
        )
        AgentInitMixin._auto_inject_provider_native_tools(fake)
        # Explicitly opted out → not registered.
        assert "image_gen" not in registry.list_tools()

    def test_already_registered_tool_left_as_is(self):
        registry = Registry()
        user_wired = get_builtin_tool("image_gen")
        registry.register_tool(user_wired)
        fake = SimpleNamespace(
            registry=registry,
            llm=_FakeLLM(native_tools=frozenset(["image_gen"])),
            config=AgentConfig(name="a"),
        )
        AgentInitMixin._auto_inject_provider_native_tools(fake)
        # User's own wiring is respected — same instance still there.
        assert registry.get_tool("image_gen") is user_wired

    def test_unknown_native_tool_skipped(self):
        registry = Registry()
        fake = SimpleNamespace(
            registry=registry,
            llm=_FakeLLM(native_tools=frozenset(["no_such_native_tool"])),
            config=AgentConfig(name="a"),
        )
        # A native tool name not in the catalog is skipped, not fatal.
        AgentInitMixin._auto_inject_provider_native_tools(fake)
        assert "no_such_native_tool" not in registry.list_tools()


# ── _resolve_tool_format ────────────────────────────────────────


class TestResolveToolFormat:

    @pytest.mark.parametrize(
        "written, read",
        [
            ("bracket", BRACKET_FORMAT),
            ("xml", XML_FORMAT),
            ("native", None),
            ("bogus", BRACKET_FORMAT),
        ],
    )
    def test_a_name_stands_for_a_format(self, written, read):
        fake = SimpleNamespace(config=AgentConfig(name="a", tool_format=written))
        assert AgentInitMixin._resolve_tool_format(fake) is read

    def test_dict_builds_custom_format(self):
        cfg = AgentConfig(
            name="a",
            tool_format={"start_char": "<", "end_char": ">"},
        )
        fake = SimpleNamespace(config=cfg)
        fmt = AgentInitMixin._resolve_tool_format(fake)
        # A dict config produces a custom ToolCallFormat carrying its markers.
        assert fmt.start_char == "<"
        assert fmt.end_char == ">"

    def test_non_str_non_dict_falls_back_to_bracket(self):
        # A tool_format that is neither str nor dict (e.g. None) is
        # defensively coerced to the bracket default.
        cfg = AgentConfig(name="a")
        cfg.tool_format = None
        fake = SimpleNamespace(config=cfg)
        assert AgentInitMixin._resolve_tool_format(fake) is BRACKET_FORMAT


# ── _init_skills ────────────────────────────────────────────────


class TestInitSkills:

    def test_discovery_failure_yields_empty_registry(self, tmp_path, monkeypatch):
        from kohakuterrarium.bootstrap import agent_init as ai_mod

        def boom(**kw):
            raise RuntimeError("scan blew up")

        monkeypatch.setattr(ai_mod, "discover_skills", boom)
        session = Session(key="s2")
        executor = Executor()
        executor._working_dir = tmp_path
        fake = SimpleNamespace(
            config=AgentConfig(name="a"),
            executor=executor,
            session=session,
            scratchpad=session.scratchpad,
        )
        AgentInitMixin._init_skills(fake)
        # Discovery failure is swallowed — registry still exists, just empty.
        assert len(fake.skills) == 0

    def test_builds_registry_and_mirrors_onto_session(self, tmp_path):
        from kohakuterrarium.skills import SkillRegistry

        session = Session(key="skill-sess")
        cfg = AgentConfig(name="a")
        executor = Executor()
        executor._working_dir = tmp_path
        fake = SimpleNamespace(
            config=cfg,
            executor=executor,
            session=session,
            scratchpad=session.scratchpad,
        )
        AgentInitMixin._init_skills(fake)
        # A SkillRegistry is created and mirrored onto session.extra so
        # plugins / studio routes can reach it without an agent ref.
        assert isinstance(fake.skills, SkillRegistry)
        assert session.extra["skills_registry"] is fake.skills


# ── _prepare_injected_input ─────────────────────────────────────


def _agent_with_slash_result(result, output_router=None):
    """An _FakeAgent whose slash dispatcher returns a fixed result."""
    agent = _FakeAgent(output_router=output_router)

    async def _stub(text):
        return result

    agent._try_slash_command_text = _stub
    return agent


class TestPrepareInjectedInput:

    async def test_slash_command_with_no_result_returns_original(self):
        # Slash dispatcher returns None → original text flows through.
        fake = _agent_with_slash_result(None)
        result = await AgentInitMixin._prepare_injected_input(fake, "/unknown", "src")
        assert result == "/unknown"

    async def test_slash_command_error_notifies_and_returns_none(self):
        from kohakuterrarium.modules.user_command.base import UserCommandResult

        notes = []
        router = SimpleNamespace(
            notify_activity=lambda kind, msg, metadata=None: notes.append((kind, msg))
        )
        fake = _agent_with_slash_result(
            UserCommandResult(error="bad command"), output_router=router
        )
        result = await AgentInitMixin._prepare_injected_input(fake, "/bad", "src")
        # Error → consumed (None) and the router was notified.
        assert result is None
        assert notes == [("command_error", "bad command")]

    async def test_consumed_command_with_output_notifies(self):
        from kohakuterrarium.modules.user_command.base import UserCommandResult

        notes = []
        router = SimpleNamespace(
            notify_activity=lambda kind, msg, metadata=None: notes.append((kind, msg))
        )
        fake = _agent_with_slash_result(
            UserCommandResult(output="done", consumed=True), output_router=router
        )
        result = await AgentInitMixin._prepare_injected_input(fake, "/ok", "src")
        # consumed → None, and the command result was surfaced.
        assert result is None
        assert notes == [("command_result", "done")]

    async def test_non_consumed_command_output_replaces_input(self):
        from kohakuterrarium.modules.user_command.base import UserCommandResult

        fake = _agent_with_slash_result(
            UserCommandResult(output="expanded text", consumed=False)
        )
        result = await AgentInitMixin._prepare_injected_input(fake, "/skill", "src")
        # Not consumed → the command's output becomes the new input turn.
        assert result == "expanded text"


# ── _try_slash_command_text ─────────────────────────────────────


class TestTrySlashCommandText:

    async def test_a_command_answers_in_the_language_of_the_computer(self, monkeypatch):
        monkeypatch.setenv("LC_ALL", "de_DE.UTF-8")
        fake = SimpleNamespace(input=None, session=None, skills=None)
        result = await AgentInitMixin._try_slash_command_text(fake, "/exit")
        assert result.output == "Die Sitzung wird beendet."

    async def test_disabled_skill_returns_error_result(self, tmp_path):
        from kohakuterrarium.skills import Skill, SkillRegistry

        registry = SkillRegistry()
        skill = Skill(
            name="deploy",
            description="d",
            body="how to deploy",
            base_dir=tmp_path,
            origin="test",
            enabled=False,
        )
        registry.add(skill)
        fake = SimpleNamespace(input=None, session=None, skills=registry)
        result = await AgentInitMixin._try_slash_command_text(fake, "/deploy")
        # A disabled skill yields an error result, not a silent None.
        assert result is not None
        assert "disabled" in result.error

    async def test_enabled_skill_returns_unconsumed_turn(self, tmp_path):
        from kohakuterrarium.skills import Skill, SkillRegistry

        registry = SkillRegistry()
        skill = Skill(
            name="review",
            description="d",
            body="how to review code",
            base_dir=tmp_path,
            origin="test",
            enabled=True,
        )
        registry.add(skill)
        fake = SimpleNamespace(input=None, session=None, skills=registry)
        result = await AgentInitMixin._try_slash_command_text(fake, "/review args")
        # An enabled skill turns into an UNconsumed turn (it feeds the LLM).
        assert result is not None
        assert result.consumed is False
        assert result.output


# ── _init_controller / _create_controller ───────────────────────


class TestInitController:
    def _agent(self, **overrides):
        registry = Registry()
        registry.register_tool(get_builtin_tool("bash"))
        executor = Executor()
        executor._working_dir = Path.cwd()
        defaults = dict(
            config=AgentConfig(name="ctrl-agent"),
            registry=registry,
            executor=executor,
            llm=_FakeLLM(),
            subagent_manager=SimpleNamespace(
                get_subagents_prompt=lambda visible=None: ""
            ),
            _known_outputs=set(),
        )
        defaults.update(overrides)
        return _FakeAgent(**defaults)

    def test_subagents_prompt_appended_only_for_text_formats(self):
        # Native providers receive sub-agents as schema; listing them in prose
        # too is the same duplication as the tool inventory.
        agent = self._agent(
            config=AgentConfig(name="ctrl-agent", tool_format="bracket"),
            subagent_manager=SimpleNamespace(
                get_subagents_prompt=lambda visible=None: "SUBAGENT-SECTION-MARKER"
            ),
        )
        AgentInitMixin._init_controller(agent)
        assert "SUBAGENT-SECTION-MARKER" in agent._controller_config.system_prompt

        native = self._agent(
            config=AgentConfig(name="ctrl-agent", tool_format="native"),
            subagent_manager=SimpleNamespace(
                get_subagents_prompt=lambda visible=None: "SUBAGENT-SECTION-MARKER"
            ),
        )
        AgentInitMixin._init_controller(native)
        assert "SUBAGENT-SECTION-MARKER" not in native._controller_config.system_prompt

    def test_subagents_section_follows_plugin_visibility(self):
        class HideSubagents(BasePlugin):
            name = "hide_subagents"

            def get_tool_visibility(self, context):
                return ToolVisibility(allowed_subagents=frozenset({"critic"}))

        def section(visible=None):
            names = [n for n in ("explore", "critic") if visible is None or visible(n)]
            return "SUBAGENTS:" + ",".join(names)

        plugins = PluginManager()
        plugins.register(HideSubagents())
        agent = self._agent(
            config=AgentConfig(name="ctrl-agent", tool_format="bracket"),
            subagent_manager=SimpleNamespace(get_subagents_prompt=section),
            plugins=plugins,
        )
        AgentInitMixin._init_controller(agent)
        assert "SUBAGENTS:critic" in agent._controller_config.system_prompt

    def test_tools_prompt_opt_out_excludes_subagent_instructions(self):
        agent = self._agent(
            config=AgentConfig(name="ctrl-agent", include_tools_in_prompt=False),
            subagent_manager=SimpleNamespace(
                get_subagents_prompt=lambda visible=None: "SUBAGENT-SECTION-MARKER"
            ),
        )
        AgentInitMixin._init_controller(agent)
        prompt = agent._controller_config.system_prompt
        assert "SUBAGENT-SECTION-MARKER" not in prompt
        assert "## Available Functions" not in prompt
        assert agent._controller_config.tool_doc_mode == "standard"

    def test_create_controller_carries_output_router(self):
        router = OutputRouter(default_output=OutputRecorder())
        agent = self._agent(output_router=router)
        AgentInitMixin._init_controller(agent)
        fresh = AgentInitMixin._create_controller(agent)
        # A freshly-created controller inherits the agent's output router.
        assert fresh.output_router is router


# ── _init_user_commands ─────────────────────────────────────────


class _RecordingInput:
    def __init__(self):
        self.commands = None
        self.context = None
        self.calls = 0

    def set_user_commands(self, commands, context):
        self.commands = commands
        self.context = context
        self.calls += 1


class _StubUserCommand:
    def __init__(self, name, override=False):
        self.name = name
        self.override = override


class _CommandPlugin(BasePlugin):
    def __init__(self, name, cmd_name, override=False):
        super().__init__()
        self.name = name
        self._cmd = _StubUserCommand(cmd_name, override=override)
        self._cmd_name = cmd_name

    def contribute_user_commands(self):
        return {self._cmd_name: self._cmd}


class TestUserCommandAggregation:
    def _agent(self, monkeypatch, plugins=None, extra=None, pkg_entries=()):
        from kohakuterrarium.bootstrap import agent_init as ai_mod

        monkeypatch.setattr(
            ai_mod, "iter_package_user_command_entries", lambda: list(pkg_entries)
        )
        return _FakeAgent(
            input=_RecordingInput(),
            session=None,
            plugins=plugins,
            _extra_user_commands=extra or {},
        )

    def test_aggregation_includes_builtins_and_plugin_command(self, monkeypatch):
        mgr = PluginManager()
        mgr.register(_CommandPlugin("goal", "goal"))
        fake = self._agent(monkeypatch, plugins=mgr)
        AgentInitMixin._init_user_commands(fake)
        assert "goal" in fake._user_command_registry
        assert "clear" in fake._user_command_registry  # a builtin
        assert fake._user_command_provenance["goal"].source == "plugin"
        # Wired into the input module.
        assert fake.input.commands is fake._user_command_registry

    def test_collision_builtin_vs_plugin_is_hard_error(self, monkeypatch):
        from kohakuterrarium.modules.user_command.aggregate import (
            UserCommandCollisionError,
        )

        mgr = PluginManager()
        mgr.register(_CommandPlugin("dup", "clear"))  # shadows a builtin
        fake = self._agent(monkeypatch, plugins=mgr)
        with pytest.raises(UserCommandCollisionError):
            AgentInitMixin._init_user_commands(fake)

    def test_plugin_override_wins_over_builtin(self, monkeypatch):
        mgr = PluginManager()
        mgr.register(_CommandPlugin("dup", "clear", override=True))
        fake = self._agent(monkeypatch, plugins=mgr)
        AgentInitMixin._init_user_commands(fake)
        assert fake._user_command_provenance["clear"].source == "plugin"

    def test_constructor_injected_command_present(self, monkeypatch):
        injected = {"mycmd": _StubUserCommand("mycmd")}
        fake = self._agent(monkeypatch, extra=injected)
        AgentInitMixin._init_user_commands(fake)
        assert fake._user_command_registry["mycmd"] is injected["mycmd"]

    def test_refresh_reflects_plugin_disable_and_fires_listener(self, monkeypatch):
        mgr = PluginManager()
        mgr.register(_CommandPlugin("goal", "goal"))
        fake = self._agent(monkeypatch, plugins=mgr)
        AgentInitMixin._init_user_commands(fake)
        seen = []
        AgentInitMixin.add_user_command_listener(fake, lambda cmds: seen.append(cmds))
        assert "goal" in fake._user_command_registry
        # Disable the plugin and refresh: /goal disappears everywhere.
        mgr.disable("goal")
        AgentInitMixin.refresh_user_commands(fake)
        assert "goal" not in fake._user_command_registry
        assert "goal" not in fake.input.commands
        assert seen and "goal" not in seen[-1]

    def test_load_package_command_class_and_skip_bad_module(self, monkeypatch):
        # One resolvable entry (points at a real builtin command class) plus one
        # broken entry that must be logged-and-skipped, not fatal.
        good = (
            "pkg-a",
            {
                "name": "pkgcmd",
                "module": "kohakuterrarium.builtins.user_commands.clear",
                "class": "ClearCommand",
            },
        )
        bad = (
            "pkg-b",
            {"name": "broken", "module": "no.such.module", "class": "Nope"},
        )
        from kohakuterrarium.bootstrap import agent_init as ai_mod

        monkeypatch.setattr(ai_mod, "ensure_package_importable", lambda _n: None)
        fake = self._agent(monkeypatch, pkg_entries=(good, bad))
        contribs = AgentInitMixin._load_package_user_command_contributions(fake)
        names = {c.name for c in contribs}
        assert "pkgcmd" in names
        assert "broken" not in names
        assert next(c for c in contribs if c.name == "pkgcmd").provenance.origin == (
            "pkg-a"
        )

    def test_list_user_commands_returns_copy(self, monkeypatch):
        fake = self._agent(monkeypatch)
        AgentInitMixin._init_user_commands(fake)
        snap = AgentInitMixin.list_user_commands(fake)
        snap["injected_after"] = object()
        assert "injected_after" not in fake._user_command_registry


class TestInitExecutor:

    def test_wires_executor_session_and_working_dir(self):
        registry = Registry()
        registry.register_tool(get_builtin_tool("bash"))
        cfg = AgentConfig(name="exec-agent")
        fake = SimpleNamespace(
            registry=registry,
            _background_mover=lambda job_id: None,
            config=cfg,
            _explicit_session=None,
            _explicit_pwd=None,
        )
        AgentInitMixin._init_executor(fake)
        # Executor created, tool mirrored, session derived from config name.
        assert isinstance(fake.executor, Executor)
        assert fake.executor.get_tool("bash") is not None
        assert fake.session.key == "exec-agent"
        assert fake.executor._agent_name == "exec-agent"
        # Working dir defaults to process cwd when no explicit pwd given.
        assert fake.executor._working_dir == Path.cwd()
        # Backward-compat accessors point at the session's state.
        assert fake.channel_registry is fake.session.channels
        assert fake.scratchpad is fake.session.scratchpad

    def test_explicit_pwd_resolved_onto_executor(self, tmp_path):
        registry = Registry()
        cfg = AgentConfig(name="a")
        fake = SimpleNamespace(
            registry=registry,
            _background_mover=lambda job_id: None,
            config=cfg,
            _explicit_session=None,
            _explicit_pwd=str(tmp_path),
        )
        AgentInitMixin._init_executor(fake)
        # Explicit pwd from API/config wins over process cwd.
        assert fake.executor._working_dir == tmp_path.resolve()

    def test_memory_path_resolved_from_agent_path(self, tmp_path):
        registry = Registry()
        cfg = AgentConfig(name="a", agent_path=tmp_path)
        cfg.memory = {"path": "mem"}
        fake = SimpleNamespace(
            registry=registry,
            _background_mover=lambda job_id: None,
            config=cfg,
            _explicit_session=None,
            _explicit_pwd=None,
        )
        AgentInitMixin._init_executor(fake)
        # memory.path is resolved against the agent's config directory.
        assert fake.executor._memory_path == tmp_path / "mem"

    def test_explicit_session_used_directly(self):
        registry = Registry()
        cfg = AgentConfig(name="a")
        explicit = Session(key="my-explicit-session")
        fake = SimpleNamespace(
            registry=registry,
            _background_mover=lambda job_id: None,
            config=cfg,
            _explicit_session=explicit,
            _explicit_pwd=None,
        )
        AgentInitMixin._init_executor(fake)
        # The injected session is used verbatim, not re-derived.
        assert fake.session is explicit


class TestEnsureSkillToolRegistered:

    def test_idempotent_when_already_registered(self):
        registry = Registry()
        first = get_builtin_tool("skill")
        registry.register_tool(first)
        fake = SimpleNamespace(registry=registry, executor=None)
        AgentInitMixin._ensure_skill_tool_registered(fake)
        # Already present → not replaced.
        assert registry.get_tool("skill") is first


class TestInitRegistry:
    def test_builds_registry_and_runs_native_tool_steps(self, monkeypatch):
        from kohakuterrarium.bootstrap import agent_init as ai_mod

        calls = []

        def fake_init_tools(cfg, reg, loader, strict=False):
            calls.append("init_tools")
            # Wire a provider-native tool the active provider can't serve.
            reg.register_tool(get_builtin_tool("image_gen"))

        monkeypatch.setattr(ai_mod, "init_tools", fake_init_tools)
        fake = _FakeAgent(
            config=AgentConfig(name="a"),
            _loader=None,
            llm=_FakeLLM(provider_name="openai"),
        )
        AgentInitMixin._init_registry(fake)
        # A fresh Registry is created, init_tools wired config entries, and
        # the unsupported-provider-native drop step ran (image_gen gone).
        assert isinstance(fake.registry, Registry)
        assert calls == ["init_tools"]
        assert "image_gen" not in fake.registry.list_tools()
