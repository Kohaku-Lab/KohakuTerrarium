"""Which model a sub-agent gets, whose client it uses, and the plugins of its own."""

import logging

import pytest

from kohakuterrarium.bootstrap.plugins import init_plugins
from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.modules.subagent import model_resolve
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.subagent.model_resolve import resolve_subagent_llm
from kohakuterrarium.modules.subagent.runtime_builders import (
    build_compact_manager,
    build_plugin_manager,
)


class _LLM:
    """A provider that can be asked for another model and lend its client."""

    def __init__(self, model="parent-model", origin=None):
        self.model, self.origin = model, origin
        self._borrowed_client = origin is not None
        self.closed = False

    def fork(self):
        return _LLM(self.model, origin=self)

    def with_model(self, name):
        if name == "bogus":
            raise ValueError(f"unknown model: {name}")
        return _LLM(name)

    async def close(self):
        self.closed = True


@pytest.fixture
def known(monkeypatch):
    """Profiles of these names exist; the model for sub-agents named x is openai/worker."""
    names = {"openai/worker", "anthropic/opus"}
    monkeypatch.setattr(model_resolve, "get_subagent_models", lambda: {})
    monkeypatch.setattr(
        model_resolve,
        "get_profile",
        lambda name, *a, **k: name if name in names else None,
    )
    monkeypatch.setattr(
        model_resolve, "_create_from_profile", lambda name: f"profile {name}"
    )
    return monkeypatch


SAME_AS_PARENT = [None, "   ", "subagent-default", "inherit", "parent", "default"]


@pytest.mark.parametrize("model", [*SAME_AS_PARENT, "bogus"])
def test_without_a_model_of_its_own_a_sub_agent_uses_a_fork_of_the_parents(
    known, model
):
    parent = _LLM()
    child = resolve_subagent_llm(parent, SubAgentConfig(name="x", model=model))
    assert child is not parent and child.origin is parent


@pytest.mark.parametrize("model", [None, "parent"])
def test_the_setting_for_its_name_goes_before_the_parents_model(known, model):
    known.setattr(model_resolve, "get_subagent_models", lambda: {"x": "openai/worker"})
    config = SubAgentConfig(name="x", model=model)
    assert resolve_subagent_llm(_LLM(), config) == "profile openai/worker"


@pytest.mark.parametrize(
    "model, result",
    [
        ("anthropic/opus", "profile anthropic/opus"),
        ("raw-model", "raw-model"),
        ("some/raw-model", "some/raw-model"),
    ],
)
def test_a_named_model_is_a_profile_or_the_name_itself(known, caplog, model, result):
    parent = _LLM()
    with caplog.at_level(logging.WARNING):
        child = resolve_subagent_llm(parent, SubAgentConfig(name="x", model=model))
    assert getattr(child, "model", child) == result
    assert caplog.text == ""


def test_an_unknown_model_with_options_is_an_error(known):
    config = SubAgentConfig(name="x", model="opus@reasoning=high")
    with pytest.raises(LLMNotConfiguredError, match="opus@reasoning=high"):
        resolve_subagent_llm(_LLM(), config)


async def test_only_a_fork_is_closed_with_its_sub_agent():
    parent = _LLM()
    fork = parent.fork()
    for llm in (fork, parent, object()):
        await model_resolve.release_forked_llm(llm)
    assert fork.closed and not parent.closed


def test_compaction_only_when_asked_for_and_with_its_own_numbers():
    assert build_compact_manager(SubAgentConfig(name="x"), _LLM()) is None
    compact = {
        "enabled": False,
        "threshold": 0.8,
        "target": 0.3,
        "cooldown_seconds": 5.0,
    }
    manager = build_compact_manager(SubAgentConfig(name="x", compact=compact), _LLM())
    found = manager.config
    assert (found.enabled, found.threshold, found.target) == (False, 0.8, 0.3)
    assert found.cooldown_seconds == 5.0
    # An empty key keeps the default of a sub-agent.
    compact = {"threshold": None, "target": 0.3}
    manager = build_compact_manager(SubAgentConfig(name="x", compact=compact), _LLM())
    assert (manager.config.threshold, manager.config.target) == (0.75, 0.3)


def test_a_plugin_of_the_config_is_there():
    config = SubAgentConfig(
        name="x", plugins=[{"name": "budget", "options": {"max_turns": 3}}]
    )
    loader = ModuleLoader(agent_path=None)
    manager = build_plugin_manager(config, loader, [], init_plugins=init_plugins)
    assert manager.get_plugin("budget") is not None
    with pytest.raises(RuntimeError, match="nothing here loads them"):
        build_plugin_manager(config, loader, [])
