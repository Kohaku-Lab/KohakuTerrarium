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
    canonical_order,
)


class TestAgentConfigInVariationSelections:
    def test_numeric_context_selection_is_accepted(self):
        cfg = AgentConfigIn(name="a", variation_selections={"context": 500000})
        assert cfg.variation_selections == {"context": 500000}


class TestAgentConfigInRequiredFields:

    def test_unknown_top_level_key_is_allowed(self):
        # extra="allow" — forward-compat keys must survive validation.
        cfg = AgentConfigIn(name="alice", some_future_field=123)
        assert cfg.some_future_field == 123


class TestNestedModuleCoercion:

    def test_a_string_names_a_builtin_subagent(self):
        cfg = AgentConfigIn(name="alice", subagents=["explore", {"name": "critic"}])
        assert [(s.name, s.type) for s in cfg.subagents] == [
            ("explore", "builtin"),
            ("critic", "builtin"),
        ]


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
