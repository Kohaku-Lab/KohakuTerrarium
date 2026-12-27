"""Studio refuses no creature config that can be loaded, and accepts no other."""

import pytest
from pydantic import ValidationError

from kohakuterrarium.core.config.load import build_agent_config
from kohakuterrarium.studio.editors.validators import AgentConfigIn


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
        {"variation_selections": {"context": 500000}},
        {"a_field_of_a_later_version": 123},
    ],
    ids=lambda extra: "+".join(extra),
)
def test_both_accept(tmp_path, extra):
    build_agent_config({"name": "alice", **extra}, tmp_path)
    AgentConfigIn(name="alice", **extra)


@pytest.mark.parametrize("config", [{}, {"tools": []}])
def test_a_config_without_a_name_has_that_of_its_folder(tmp_path, config):
    assert build_agent_config(config, tmp_path).name == tmp_path.name
    AgentConfigIn(**config)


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
def test_both_refuse(tmp_path, extra):
    with pytest.raises(Exception):
        build_agent_config({"name": "alice", **extra}, tmp_path)
    with pytest.raises(ValidationError):
        AgentConfigIn(name="alice", **extra)
