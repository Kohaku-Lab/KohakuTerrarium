"""Behavior tests for :mod:`kohakuterrarium.studio.editors.validators`.

``validators.py`` is the pydantic mirror of ``core.config.types.AgentConfig``
used at the HTTP boundary to validate creature-save bodies. The contract:

* a minimal body (just ``name``) validates and fills documented defaults;
* nested module lists coerce into their typed sub-models;
* a missing required field / wrong type raises ``ValidationError``;
* unknown keys are *allowed* (``extra="allow"``) — the framework loads
  through its own dataclasses, so the mirror must not reject forward-compat
  keys;
* ``canonical_order()`` returns every top-level field name, in declaration
  order, for YAML serialization.
"""

from pydantic import ValidationError
import pytest

from kohakuterrarium.core.config.load import build_agent_config
from kohakuterrarium.studio.editors.validators import (
    AgentConfigIn,
    OutputConfigIn,
    SubAgentConfigItemIn,
    ToolConfigItemIn,
    canonical_order,
)


class TestAgentConfigInVariationSelections:
    def test_numeric_context_selection_is_accepted(self):
        cfg = AgentConfigIn(name="a", variation_selections={"context": 500000})
        assert cfg.variation_selections == {"context": 500000}


class TestAgentConfigInDefaults:
    def test_minimal_body_fills_documented_defaults(self):
        cfg = AgentConfigIn(name="alice")
        # Defaults mirror core/config/types.AgentConfig.
        assert cfg.version == "1.0"
        assert cfg.temperature == 0.7
        assert cfg.reasoning_effort == "medium"
        assert cfg.tool_doc_mode == "standard"
        assert cfg.mcp_tool_listing == "compact"
        assert cfg.system_prompt == "You are a helpful assistant."
        # Collection fields default to fresh empty containers.
        assert cfg.tools == []
        assert cfg.subagents == []
        assert cfg.triggers == []
        assert cfg.mcp_servers == []

    def test_removed_sub_agent_depth_key_is_not_a_field_but_still_accepted(self):
        assert "max_subagent_depth" not in AgentConfigIn.model_fields
        cfg = AgentConfigIn(name="alice", max_subagent_depth=2)
        assert cfg.model_dump()["max_subagent_depth"] == 2

    def test_input_and_output_default_to_their_submodels(self):
        cfg = AgentConfigIn(name="alice")
        # The nested input/output configs are real sub-models, not dicts.
        assert cfg.input.type == "cli"
        assert cfg.input.prompt == "> "
        assert isinstance(cfg.output, OutputConfigIn)
        assert cfg.output.type == "stdout"

    def test_default_factories_are_not_shared_between_instances(self):
        a = AgentConfigIn(name="a")
        b = AgentConfigIn(name="b")
        a.tools.append(ToolConfigItemIn(name="bash"))
        # Mutating one instance's list must not bleed into the other.
        assert b.tools == []


class TestAgentConfigInRequiredFields:
    def test_a_name_of_the_wrong_type_raises(self):
        with pytest.raises(ValidationError) as exc:
            AgentConfigIn(name=["alice"])
        assert any(e["loc"] == ("name",) for e in exc.value.errors())

    def test_wrong_type_for_temperature_raises(self):
        with pytest.raises(ValidationError):
            AgentConfigIn(name="alice", temperature="hot")

    def test_invalid_mcp_tool_listing_raises(self):
        with pytest.raises(ValidationError):
            AgentConfigIn(name="alice", mcp_tool_listing="verbose")

    def test_unknown_top_level_key_is_allowed(self):
        # extra="allow" — forward-compat keys must survive validation.
        cfg = AgentConfigIn(name="alice", some_future_field=123)
        assert cfg.some_future_field == 123


class TestNestedModuleCoercion:
    def test_tool_dicts_coerce_to_typed_items(self):
        cfg = AgentConfigIn(
            name="alice",
            tools=[{"name": "bash"}, {"name": "read", "type": "builtin"}],
        )
        assert all(isinstance(t, ToolConfigItemIn) for t in cfg.tools)
        # Default 'type' fills in for the first entry.
        assert cfg.tools[0].type == "builtin"

    def test_tool_item_missing_name_raises(self):
        with pytest.raises(ValidationError) as exc:
            AgentConfigIn(name="alice", tools=[{"type": "builtin"}])
        # The error path points at the offending list element's name.
        assert any("name" in e["loc"] for e in exc.value.errors())

    def test_subagent_dicts_coerce_with_defaults(self):
        cfg = AgentConfigIn(
            name="alice",
            subagents=[{"name": "explore"}],
        )
        sub = cfg.subagents[0]
        assert isinstance(sub, SubAgentConfigItemIn)
        assert sub.type == "builtin"
        assert sub.can_modify is False
        assert sub.tools == []
        # Model selector defaults to empty (inherit the parent creature).
        assert sub.model == ""

    def test_a_string_names_a_builtin_subagent(self):
        cfg = AgentConfigIn(name="alice", subagents=["explore", {"name": "critic"}])
        assert [(s.name, s.type) for s in cfg.subagents] == [
            ("explore", "builtin"),
            ("critic", "builtin"),
        ]

    def test_subagent_model_selector_is_a_first_class_field(self):
        cfg = AgentConfigIn(
            name="alice",
            subagents=[{"name": "explore", "model": "codex/gpt-5.5"}],
        )
        assert cfg.subagents[0].model == "codex/gpt-5.5"

    def test_named_outputs_coerce_recursively(self):
        cfg = AgentConfigIn(
            name="alice",
            output={"type": "stdout", "named_outputs": {"tts": {"type": "tts"}}},
        )
        assert cfg.output.named_outputs["tts"].type == "tts"


class TestWhatLoadingAccepts:
    """Studio refuses no file that a creature can be loaded from, and no more."""

    @pytest.mark.parametrize(
        "extra",
        [
            {"tools": ["bash", {"name": "read"}]},
            {"subagents": ["explore"]},
            {"subagents": [{"name": "explore", "tools": None, "can_modify": None}]},
            {"subagents": [{"name": "explore", "options": None, "model": None}]},
            {"plugins": ["budget", {"name": "sandbox"}]},
            {"output_wiring": ["root", {"to": "root"}]},
            {"memory": False},
            {"pwd_guard": False},
            {"plugins": None, "mcp_servers": None, "memory": None, "history": None},
            {"input": None, "output": None, "output_wiring": None},
            {"tools": None, "subagents": None, "triggers": None},
            {"triggers": ["timer", {"type": "context"}]},
        ],
        ids=lambda extra: "+".join(extra),
    )
    def test_both_accept(self, tmp_path, extra):
        build_agent_config({"name": "alice", **extra}, tmp_path)
        assert AgentConfigIn(name="alice", **extra).name == "alice"

    @pytest.mark.parametrize("config", [{}, {"tools": []}])
    def test_a_config_without_a_name_has_that_of_its_folder(self, tmp_path, config):
        assert build_agent_config(config, tmp_path).name == tmp_path.name
        assert AgentConfigIn(**config).name is None

    @pytest.mark.parametrize(
        "extra",
        [
            {"subagents": [7]},
            {"triggers": [7]},
            {"triggers": ["channel"]},
            {"pwd_guard": None},
            {"output_wiring": [7]},
        ],
        ids=repr,
    )
    def test_both_refuse(self, tmp_path, extra):
        with pytest.raises(Exception):
            build_agent_config({"name": "alice", **extra}, tmp_path)
        with pytest.raises(ValidationError):
            AgentConfigIn(name="alice", **extra)


class TestCanonicalOrder:
    def test_returns_every_top_level_field(self):
        order = canonical_order()
        # Every declared field appears exactly once.
        assert set(order) == set(AgentConfigIn.model_fields.keys())
        assert len(order) == len(set(order))

    def test_declaration_order_preserved(self):
        order = canonical_order()
        # 'name' is declared first; 'output_wiring' last.
        assert order[0] == "name"
        assert order[-1] == "output_wiring"
        # 'input' is declared before 'output'.
        assert order.index("input") < order.index("output")
