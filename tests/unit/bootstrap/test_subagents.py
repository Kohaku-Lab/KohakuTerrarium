"""Unit tests for :mod:`kohakuterrarium.bootstrap.subagents`."""

import re
import textwrap

import pytest
import yaml

from kohakuterrarium.bootstrap.subagents import (
    create_subagent_config,
    init_subagents,
    unused_settings,
)
from kohakuterrarium.builtins.subagent_catalog import get_builtin_subagent_config
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.config.types import (
    AgentConfig,
    SubAgentConfigItem,
)
from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.modules.subagent import SubAgentManager
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.testing.llm import ScriptedLLM

# ── create_subagent_config: builtin ─────────────────────────────


class TestCreateSubAgentConfigBuiltin:
    @pytest.mark.parametrize(
        "name",
        ["no_such_subagent", "worker", "plan", "research", "coordinator", "response"],
    )
    def test_unknown_builtin_warns_and_returns_none(self, name, caplog):
        item = SubAgentConfigItem(name=name, type="builtin")
        assert create_subagent_config(item, loader=None) is None
        assert name in caplog.text
        assert "Skipping unavailable builtin sub-agent" in caplog.text
        assert "kt-biome" in caplog.text

    @pytest.mark.parametrize("strict", [True, False])
    async def test_older_biome_config_still_builds_and_runs(
        self, tmp_path, caplog, strict
    ):
        config_path = tmp_path / "config.yaml"
        config_path.write_text(
            "name: older_biome\n"
            "tools:\n"
            "  - {name: read, type: builtin}\n"
            "subagents:\n"
            "  - {name: explore, type: builtin}\n"
            "  - {name: worker, type: builtin}\n"
            "  - {name: plan, type: builtin}\n"
            "  - {name: research, type: builtin}\n"
            "  - {name: coordinator, type: builtin}\n"
            "  - {name: critic, type: builtin}\n"
            "  - {name: response, type: builtin}\n",
            encoding="utf-8",
        )
        agent = await Agent.build(
            config_path,
            llm=ScriptedLLM(["Still operational."]),
            io="headless",
            strict=strict,
            pwd=tmp_path,
        )
        try:
            assert set(agent.subagent_manager.list_subagents()) == {
                "explore",
                "critic",
                "fork",
            }
            assert set(agent.registry.list_subagents()) == {
                "explore",
                "critic",
                "fork",
            }
            for name in ("worker", "plan", "research", "coordinator", "response"):
                assert f"Skipping unavailable builtin sub-agent {name!r}" in caplog.text
            await agent.start()
            result = await agent.run("Check startup.")
            assert result.text == "Still operational."
        finally:
            await agent.stop()

    def test_interactive_builtin_warns_once_and_loads(self, caplog):
        item = SubAgentConfigItem(name="explore", type="builtin", interactive=True)
        cfg = create_subagent_config(item, loader=None)
        assert cfg == create_subagent_config(
            SubAgentConfigItem(name="explore", type="builtin"), loader=None
        )
        assert caplog.text.count("'explore' sets interactive") == 1

    def test_output_to_on_a_builtin_warns_once_and_loads(self, caplog):
        item = SubAgentConfigItem(
            name="explore",
            type="builtin",
            options={"output_to": "external", "return_as_context": True},
        )
        cfg = create_subagent_config(item, loader=None)
        assert cfg == create_subagent_config(
            SubAgentConfigItem(name="explore", type="builtin"), loader=None
        )
        assert caplog.text.count("'explore' sets output_to") == 1
        assert caplog.text.count("'explore' sets return_as_context") == 1

    def test_known_builtin_loads(self):
        # ``explore`` is a real builtin sub-agent — it MUST resolve.
        item = SubAgentConfigItem(name="explore", type="builtin")
        cfg = create_subagent_config(item, loader=None)
        assert isinstance(cfg, SubAgentConfig)
        assert cfg.name == "explore"

    def test_overlays_options(self):
        item = SubAgentConfigItem(
            name="explore",
            type="builtin",
            options={
                "extra_prompt": "extra text",
                "extra_prompt_file": "extra.md",
                "default_plugins": ["auto-compact"],
                "plugins": [{"name": "x"}],
                "compact": {"max_tokens": 1000},
                "model": "gpt-4",
                "max_turns": 20,
                "timeout": 900,
                "notify_controller_on_background_complete": False,
            },
        )
        cfg = create_subagent_config(item, loader=None)
        # ``explore`` is a real builtin — overlay MUST apply to the loaded config.
        assert cfg is not None
        assert cfg.extra_prompt == "extra text"
        assert cfg.extra_prompt_file == "extra.md"
        assert cfg.default_plugins == ["auto-compact"]
        assert cfg.notify_controller_on_background_complete is False
        assert cfg.model == "gpt-4"
        assert cfg.max_turns == 20
        assert cfg.timeout == 900


def _loaded(tmp_path, entry):
    """The entry as KT reads it from a creature's config file."""
    (tmp_path / "config.yaml").write_text(
        yaml.safe_dump({"name": "a", "subagents": [entry]}), encoding="utf-8"
    )
    return load_agent_config(tmp_path).subagents[0]


class TestSettingsOfABuiltinEntry:
    @pytest.mark.parametrize(
        ("key", "value"),
        [
            ("system_prompt", "Only look at tests."),
            ("description", "Looks at tests."),
            ("tools", ["grep"]),
            ("tools", []),
            ("can_modify", True),
            ("fork_context", True),
            ("memory_path", "./notes"),
            ("tool_format", "bracket"),
            ("budget_inherit", False),
            ("budget_allocation", 7),
            ("max_turns", 3),
        ],
    )
    @pytest.mark.parametrize("nested", [False, True])
    def test_a_setting_overrides_the_presets_and_nothing_else(
        self, tmp_path, key, value, nested
    ):
        given = {"options": {key: value}} if nested else {key: value}
        item = _loaded(tmp_path, {"name": "explore", **given})
        expected = get_builtin_subagent_config("explore")
        assert getattr(expected, key) != value
        setattr(expected, key, value)
        assert create_subagent_config(item, loader=None) == expected
        assert unused_settings(item) == []

    def test_the_entry_itself_wins_over_its_options_block(self, tmp_path):
        entry = {"name": "explore", "max_turns": 3, "options": {"max_turns": 9}}
        config = create_subagent_config(_loaded(tmp_path, entry), loader=None)
        assert config.max_turns == 3

    @pytest.mark.parametrize("empty", [None, ""])
    def test_an_empty_key_leaves_the_preset(self, tmp_path, empty):
        entry = {"name": "memory_write", "tools": None, "description": empty}
        entry |= {"can_modify": None, "plugins": None, "options": None}
        entry |= {"system_prompt": empty}
        config = create_subagent_config(_loaded(tmp_path, entry), loader=None)
        assert config == get_builtin_subagent_config("memory_write")

    def test_a_prompt_file_replaces_the_presets_text(self, tmp_path):
        (tmp_path / "mine.md").write_text("From my file.", encoding="utf-8")
        item = _loaded(tmp_path, {"name": "critic", "prompt_file": "mine.md"})
        config = create_subagent_config(item, loader=None)
        assert config.load_prompt(tmp_path) == "From my file."

    def test_an_extra_prompt_follows_the_presets_text(self, tmp_path):
        item = _loaded(tmp_path, {"name": "critic", "extra_prompt": "PASS or FAIL."})
        prompt = create_subagent_config(item, loader=None).load_prompt(tmp_path)
        assert prompt.startswith(get_builtin_subagent_config("critic").system_prompt)
        assert prompt.endswith("PASS or FAIL.")


class TestUnusedSettings:
    @pytest.mark.parametrize(
        ("entry", "says"),
        [
            ({"prompt": "Map."}, "'explore' sets `prompt`.*mean `system_prompt`"),
            ({"max_turn": 3}, "'explore' sets `max_turn`.*mean `max_turns`"),
            ({"zebra": 3}, "'explore' sets `zebra`, which KT does not know"),
            ({"options": {"zebra": 3}}, "'explore' sets `zebra`"),
            ({7: 3}, "'explore' sets `7`"),
            ({"temperature": 0.1}, "`temperature`.*no effect"),
            ({"stateless": False}, "`stateless`.*no effect"),
            ({"modifying_tools": ["bash"]}, "`modifying_tools`.*no effect"),
            ({"interactive": True}, "sets interactive"),
            ({"context_mode": "queue_append"}, "`context_mode`.*no effect"),
            ({"output_to": "external"}, "sets output_to"),
            ({"output_module": "tts"}, "sets output_to"),
            ({"return_as_context": True}, "sets return_as_context"),
            ({"module": "./m.py"}, "`module`.*built-in"),
            ({"config": "C"}, "`config`.*built-in"),
            (
                {"system_prompt": "x", "prompt_file": "p.md"},
                "`prompt_file`.*`system_prompt`",
            ),
        ],
    )
    def test_is_named_once_and_logged_once(self, tmp_path, caplog, entry, says):
        item = _loaded(tmp_path, {"name": "explore", **entry})
        (note,) = unused_settings(item)
        assert re.search(says, note)
        assert create_subagent_config(item, loader=None, strict=True) is not None
        assert caplog.text.count(note) == 1

    def test_a_custom_entry_is_read_the_same_way(self, tmp_path, caplog):
        entry = {"name": "mapper", "type": "custom", "prompt": "Map."}
        item = _loaded(tmp_path, entry | {"module": "./m.py", "interactive": True})
        notes = unused_settings(item)
        assert len(notes) == 3
        assert "`module`, which has no effect without `config`" in " ".join(notes)
        create_subagent_config(item, loader=None)
        assert [caplog.text.count(note) for note in notes] == [1, 1, 1]

    def test_what_asks_for_the_usual_is_not_named(self, tmp_path):
        entry = {"name": "explore", "type": "builtin", "stateless": True}
        entry |= {"interactive": False, "temperature": None, "return_as_context": False}
        assert unused_settings(_loaded(tmp_path, entry)) == []


# ── create_subagent_config: custom with module + config_name ────


class TestCreateSubAgentConfigCustomModule:
    def test_no_loader_returns_none(self):
        item = SubAgentConfigItem(
            name="custom_sa",
            type="custom",
            module="some/module.py",
            config_name="MY_CFG",
        )
        assert create_subagent_config(item, loader=None) is None

    def test_load_failure_returns_none(self, tmp_path):
        loader = ModuleLoader(agent_path=tmp_path)
        item = SubAgentConfigItem(
            name="custom_sa",
            type="custom",
            module="missing.py",
            config_name="X",
        )
        assert create_subagent_config(item, loader=loader) is None

    def test_load_success(self, tmp_path):
        custom = tmp_path / "custom"
        custom.mkdir()
        (custom / "sa.py").write_text(textwrap.dedent("""
                from kohakuterrarium.modules.subagent.config import SubAgentConfig

                MY_CFG = SubAgentConfig(
                    name="my_sa",
                    description="custom sub-agent",
                    tools=["bash"],
                )
                """))
        loader = ModuleLoader(agent_path=tmp_path)
        item = SubAgentConfigItem(
            name="my_sa",
            type="custom",
            module="custom/sa.py",
            config_name="MY_CFG",
        )
        cfg = create_subagent_config(item, loader=loader)
        assert cfg is not None
        assert cfg.name == "my_sa"

    def test_module_config_honours_option_overrides(self, tmp_path):
        # A module-loaded config must still pick up creature-level inline
        # overrides (notably ``model``) — previously dropped on this path.
        custom = tmp_path / "custom"
        custom.mkdir()
        (custom / "sa.py").write_text(textwrap.dedent("""
                from kohakuterrarium.modules.subagent.config import SubAgentConfig

                MY_CFG = SubAgentConfig(name="my_sa", description="d", tools=["bash"])
                """))
        loader = ModuleLoader(agent_path=tmp_path)
        item = SubAgentConfigItem(
            name="my_sa",
            type="custom",
            module="custom/sa.py",
            config_name="MY_CFG",
            options={"model": "codex/gpt-5.5"},
        )
        cfg = create_subagent_config(item, loader=loader)
        assert cfg is not None
        assert cfg.model == "codex/gpt-5.5"

    def test_an_entry_never_changes_the_module_it_comes_from(self, tmp_path):
        shared = SubAgentConfig("my_sa")
        loader = ModuleLoader(agent_path=tmp_path)
        loader.load_config_object = lambda **_: shared
        entry = {"name": "my_sa", "type": "custom", "module": "sa.py"}
        item = _loaded(tmp_path, entry | {"config": "MY_CFG", "tools": ["read"]})
        config = create_subagent_config(item, loader=loader)
        assert config.tools == ["read"]
        assert shared == SubAgentConfig("my_sa")

    @pytest.mark.parametrize("where", ["module", "entry"])
    def test_older_output_to_warns_once_and_loads(self, tmp_path, caplog, where):
        setting = ", output_to=OutputTarget.EXTERNAL" if where == "module" else ""
        (tmp_path / "sa.py").write_text(
            "from kohakuterrarium.modules.subagent.config import (\n"
            "    OutputTarget,\n    SubAgentConfig,\n)\n\n"
            f'MY_CFG = SubAgentConfig(name="my_sa", description="d"{setting})\n'
        )
        item = SubAgentConfigItem(
            name="my_sa",
            type="custom",
            module="sa.py",
            config_name="MY_CFG",
            options={"output_to": "external"} if where == "entry" else {},
        )
        cfg = create_subagent_config(item, loader=ModuleLoader(agent_path=tmp_path))
        assert cfg == SubAgentConfig(name="my_sa", description="d")
        assert caplog.text.count("'my_sa' sets output_to") == 1


# ── create_subagent_config: inline custom config from options ───


class TestCreateSubAgentConfigInline:
    def test_inline_options_built_into_config(self):
        item = SubAgentConfigItem(
            name="inline_sa",
            type="custom",
            description="inline description",
            tools=["read", "write"],
            options={
                "system_prompt": "You are inline.",
                "max_turns": 5,
            },
        )
        cfg = create_subagent_config(item, loader=None)
        assert cfg is not None
        assert cfg.name == "inline_sa"
        assert cfg.system_prompt == "You are inline."
        assert cfg.max_turns == 5
        assert cfg.tools == ["read", "write"]

    def test_inline_output_to_warns_once(self, caplog):
        item = SubAgentConfigItem(
            name="voice",
            type="custom",
            options={"output_to": "external", "return_as_context": True},
        )
        cfg = create_subagent_config(item, loader=None)
        assert cfg == SubAgentConfig(name="voice", description="voice sub-agent")
        assert caplog.text.count("'voice' sets output_to") == 1
        assert caplog.text.count("'voice' sets return_as_context") == 1

    def test_inline_model_selector_threads_through(self):
        # A per-sub-agent ``model`` (config-loading folds a top-level key
        # into options) reaches the SubAgentConfig for both custom-inline
        # and builtin paths.
        item = SubAgentConfigItem(
            name="inline_sa",
            type="custom",
            options={"system_prompt": "x", "model": "codex/gpt-5.5"},
        )
        cfg = create_subagent_config(item, loader=None)
        assert cfg is not None
        assert cfg.model == "codex/gpt-5.5"


# ── create_subagent_config: unknown type ────────────────────────


class TestUnknownType:
    def test_unknown_type_returns_none(self):
        item = SubAgentConfigItem(name="x", type="totally_unknown")
        assert create_subagent_config(item, loader=None) is None


# ── init_subagents ──────────────────────────────────────────────


class TestInitSubAgents:
    def test_registers_into_manager_and_registry(self, tmp_path):
        from kohakuterrarium.core.jobs.executor import Executor

        cfg = AgentConfig(
            name="a",
            subagents=[
                SubAgentConfigItem(
                    name="inline_sa",
                    type="custom",
                    description="d",
                    options={"system_prompt": "x"},
                ),
            ],
        )
        ex = Executor()
        registry = Registry()
        manager = SubAgentManager(
            parent_registry=registry,
            llm=None,
            agent_path=tmp_path,
            job_store=ex.job_store,
        )
        init_subagents(cfg, manager, loader=None)
        assert "inline_sa" in manager.list_subagents()
        assert "inline_sa" in registry.list_subagents()

    def test_skips_failed_entries(self, tmp_path):
        from kohakuterrarium.core.jobs.executor import Executor

        cfg = AgentConfig(
            name="a",
            subagents=[
                SubAgentConfigItem(name="ghost", type="builtin"),
                SubAgentConfigItem(
                    name="inline_sa",
                    type="custom",
                    options={"system_prompt": "ok"},
                ),
            ],
        )
        ex = Executor()
        registry = Registry()
        manager = SubAgentManager(
            parent_registry=registry,
            llm=None,
            agent_path=tmp_path,
            job_store=ex.job_store,
        )
        init_subagents(cfg, manager, loader=None)
        # ghost skipped; inline_sa registered.
        assert "ghost" not in manager.list_subagents()
        assert "inline_sa" in manager.list_subagents()


# ── strict mode ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    "item, says",
    [
        (
            SubAgentConfigItem(name="mapper", options={"system_prompt": "Map."}),
            r"'mapper' defines `system_prompt` .*`type: custom`",
        ),
        (
            SubAgentConfigItem(name="mapper", options={"prompt": "Map."}),
            r"'mapper' defines `prompt` .*`type: custom`",
        ),
        (
            SubAgentConfigItem(name="mapper", module="./mapper.py", tools=["read"]),
            r"'mapper' defines `module`, `tools` .*`type: custom`",
        ),
        (
            SubAgentConfigItem(
                name="mapper", type="custom", module="./gone.py", config_name="C"
            ),
            r"Failed to load custom sub-agent 'mapper': .*gone\.py",
        ),
        (SubAgentConfigItem(name="mapper", type="inline"), r"'inline' .*'mapper'"),
    ],
)
def test_an_entry_that_would_be_dropped_is_an_error_in_strict_mode(
    tmp_path, caplog, item, says
):
    config = AgentConfig(
        name="a", agent_path=tmp_path, subagents=[item], fork_enabled=False
    )
    with pytest.raises(ConfigError, match=says):
        Agent(config, llm=ScriptedLLM(["ok"]))

    lenient = Agent(config, llm=ScriptedLLM(["ok"]), strict=False)
    assert lenient.subagent_manager.list_subagents() == []
    assert "mapper" in caplog.text
