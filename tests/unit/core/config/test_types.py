"""Unit tests for :mod:`kohakuterrarium.core.config.types`."""

import copy
import dataclasses

from kohakuterrarium.core.config.types import (
    AgentConfig,
    InputConfig,
    OutputConfig,
    OutputConfigItem,
    SubAgentConfigItem,
    ToolConfigItem,
    TriggerConfig,
)

# ── default factories isolated per instance ──────────────────────


class TestDefaultFactories:
    def test_input_options_independent(self):
        a = InputConfig()
        b = InputConfig()
        a.options["x"] = 1
        assert b.options == {}

    def test_mcp_tool_listing_is_last_to_keep_positional_slots(self):
        fields = [f.name for f in dataclasses.fields(AgentConfig)]
        assert fields[-1] == "mcp_tool_listing"
        assert fields[:2] == ["name", "version"]

    def test_agent_config_lists_independent(self):
        a = AgentConfig(name="a")
        b = AgentConfig(name="b")
        a.tools.append(ToolConfigItem(name="x"))
        assert b.tools == []
        a.variation_selections["k"] = "v"
        assert b.variation_selections == {}

    def test_output_config_named_outputs_independent(self):
        a = OutputConfig()
        b = OutputConfig()
        a.named_outputs["x"] = OutputConfigItem()
        assert b.named_outputs == {}


# ── dataclass shapes ─────────────────────────────────────────────


class TestDataclassDefaults:
    def test_input_config(self):
        c = InputConfig()
        assert c.type == "cli"
        assert c.prompt == "> "
        assert c.options == {}

    def test_trigger_config_requires_type(self):
        c = TriggerConfig(type="timer")
        assert c.name is None
        assert c.options == {}

    def test_tool_config_item_defaults(self):
        c = ToolConfigItem(name="bash")
        assert c.type == "builtin"
        assert c.options == {}

    def test_subagent_config_defaults(self):
        c = SubAgentConfigItem(name="explore")
        assert (c.description, c.tools, c.can_modify) == (None, None, None)
        assert c.interactive is False

    def test_output_config_defaults(self):
        c = OutputConfig()
        assert c.type == "stdout"

    def test_older_controller_direct_false_warns_once_and_is_not_stored(self, caplog):
        c = OutputConfig(controller_direct=False)
        assert c == OutputConfig()
        assert "controller_direct" not in dataclasses.asdict(c)
        copy.deepcopy(c)
        dataclasses.replace(c, type="tui")
        assert caplog.text.count("controller_direct: false, which has no effect") == 1

    def test_older_controller_direct_true_is_what_happens_anyway(self, caplog):
        assert OutputConfig(controller_direct=True) == OutputConfig()
        assert caplog.text == ""

    def test_agent_config_defaults(self):
        c = AgentConfig(name="x")
        assert c.version == "1.0"
        assert c.temperature == 0.7
        assert c.tool_doc_mode == "standard"
        assert c.background_jobs is True
        assert c.mcp_tool_listing == "compact"
        assert c.include_tools_in_prompt is True
        assert c.sanitize_orphan_tool_calls is True
        assert c.tool_format == "native"
        assert isinstance(c.input, InputConfig)
        assert isinstance(c.output, OutputConfig)


# ── get_api_key ──────────────────────────────────────────────────


class TestGetApiKey:
    def test_returns_env(self, monkeypatch):
        monkeypatch.setenv("MY_KEY", "secret")
        c = AgentConfig(name="x", api_key_env="MY_KEY")
        assert c.get_api_key() == "secret"

    def test_missing_returns_none(self, monkeypatch):
        monkeypatch.delenv("ABSENT_KEY_XYZ", raising=False)
        c = AgentConfig(name="x", api_key_env="ABSENT_KEY_XYZ")
        assert c.get_api_key() is None
