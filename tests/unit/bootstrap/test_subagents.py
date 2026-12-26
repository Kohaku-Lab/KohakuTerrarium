"""Unit tests for :mod:`kohakuterrarium.bootstrap.subagents`."""

import re

import pytest
import yaml

from kohakuterrarium.bootstrap.subagents import (
    create_subagent_config,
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
from kohakuterrarium.errors import ConfigError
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


def _loaded(tmp_path, entry):
    """The entry as KT reads it from a creature's config file."""
    (tmp_path / "config.yaml").write_text(
        yaml.safe_dump({"name": "a", "subagents": [entry]}), encoding="utf-8"
    )
    return load_agent_config(tmp_path).subagents[0]


@pytest.mark.parametrize(
    ("name", "own", "folder"),
    [
        ("memory_read", {}, "notes"),
        ("memory_write", {}, "notes"),
        ("memory_read", {"memory_path": "./other"}, "./other"),
        ("explore", {}, None),
    ],
)
def test_the_memory_folder_of_the_config_is_that_of_its_helpers(name, own, folder):
    item = SubAgentConfigItem(name=name, type="builtin", options=own)
    creature = AgentConfig(name="a", memory={"path": "notes"})
    made = create_subagent_config(item, loader=None, creature=creature)
    assert made.memory_path == folder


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
