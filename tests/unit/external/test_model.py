"""``external/model.py``: model identity, switching and the KT compaction default."""

from dataclasses import replace

import pytest

from kohakuterrarium.builtins.user_commands.compact import CompactCommand
from kohakuterrarium.builtins.user_commands.model import ModelCommand
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.agent import model as model_mixin
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.errors import (
    ExternalBackendBindingError,
    ExternalCreatureUnsupportedError,
    ModelSelectionRestrictedError,
    TurnError,
)
from kohakuterrarium.modules.plugin import ModelIdentity, PluginContext
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.testing.llm import ScriptedLLM

from tests.unit._fakes.package_backend import (
    install_harness_package,
    kt_home,  # noqa: F401
)
from tests.unit.external.conftest import build, install_echo, silent


@pytest.fixture
def harness(kt_home):
    """Install the bound backend and ``echo/e``; build its creature on ``fakeh/h-1``."""

    def install(**settings):
        install_harness_package(kt_home, **settings)
        install_echo(kt_home, credentials="none")
        return Agent(AgentConfig(name="ext"), llm="fakeh/h-1", **silent())

    return install


def _plain():
    return Agent(AgentConfig(name="plain"), llm=ScriptedLLM(["x"]), **silent())


def _identity(agent):
    return PluginContext(_host_agent=agent).model_identity


def _listed(agent):
    return ModelCommand()._list_models(UserCommandContext(agent=agent)).output


class TestIdentity:
    def test_plugins_and_sub_agents_see_the_selected_model(self, harness):
        agent = harness()
        assert _identity(agent) == ModelIdentity(
            provider="fakeh",
            provider_name="fakeh",
            preset="h-1",
            model="m1",
            selected_variations={},
        )
        assert agent.controller.llm is agent.llm is agent.subagent_manager.llm

    def test_an_explicit_model_must_be_of_its_backend(self, harness):
        cls = type(harness())
        for llm, reason in (
            ("echo/e", "not a model"),
            (ScriptedLLM(["x"]), "provider instance"),
        ):
            with pytest.raises(ExternalBackendBindingError, match=reason):
                cls(AgentConfig(name="ext"), llm=llm, **silent())

    def test_an_unbound_default_model_is_ignored(self):
        creature, _ = build()
        assert creature.llm.model == "" and creature.llm_identifier() == ""
        assert _identity(creature) == ModelIdentity()

    async def test_the_compact_command_says_that_it_is_off(self):
        creature, _ = build()
        result = await CompactCommand().execute("", UserCommandContext(agent=creature))
        assert result.error == "Compaction not configured."


class TestSwitch:
    @pytest.mark.parametrize(
        "selector, model, backend",
        [("fakeh/h-2", "m2", "fakeh"), ("echo/e", "m", "echo")],
    )
    async def test_the_harness_gets_the_model_before_the_next_turn(
        self, harness, selector, model, backend
    ):
        agent = harness()
        async with agent:
            assert agent.switch_model(selector) == selector
            assert (agent.llm.model, agent.llm_identifier()) == (model, selector)
            assert agent.models == []
            # Whoever writes now, in a turn that goes on, is still the one before.
            assert agent.answering_model() == "fakeh/h-1"
            await agent.run("go")
            assert agent.answering_model() == selector
        [(given, options)] = agent.models
        assert given == model
        assert (options["identifier"], options["backend_type"]) == (selector, backend)

    def test_variation_only_switch_captures_a_detached_identity(
        self, harness, monkeypatch
    ):
        agent = harness()
        before = _identity(agent)
        profile = replace(agent.llm.profile, selected_variations={"reasoning": "high"})
        monkeypatch.setattr(
            "kohakuterrarium.external.model.resolve_controller_llm",
            lambda *args, **kwargs: profile,
        )
        agent.switch_model("fakeh/h-1@reasoning=high")
        profile.selected_variations.clear()
        assert _identity(agent) == replace(
            before, selected_variations={"reasoning": "high"}
        )
        assert before.selected_variations == {}

    async def test_failed_set_model_restores_the_previous_model(self, harness):
        agent = harness()
        before = _identity(agent)

        async def refuse(model, options):
            raise RuntimeError("model unavailable")

        agent.set_model = refuse
        async with agent:
            agent.switch_model("fakeh/h-2")
            assert _identity(agent).preset == "h-2"
            with pytest.raises(TurnError, match="model unavailable"):
                await agent.run("go")
        assert agent.llm_identifier() == "fakeh/h-1" and _identity(agent) == before

    def test_locked_creature_refuses_another_backend(self, harness):
        agent = harness(locked_creature=True)
        with pytest.raises(ModelSelectionRestrictedError, match="can only use models"):
            agent.switch_model("echo/e")
        assert agent.llm_identifier() == "fakeh/h-1"
        assert "fakeh/h-2" in _listed(agent) and "echo/e" not in _listed(agent)
        assert "echo/e" in _listed(_plain())

    def test_exclusive_models_refuse_a_normal_creature_first(self, harness):
        harness(exclusive_models=True)
        agent = _plain()
        result = ModelCommand()._switch_model(
            "fakeh/h-1", UserCommandContext(agent=agent)
        )
        assert "can only be used by" in (result.error or "")
        with pytest.raises(ModelSelectionRestrictedError, match="can only be used"):
            agent.switch_model("fakeh/h-1")
        assert isinstance(agent.llm, ScriptedLLM)

    def test_unknown_model_is_a_value_error(self, harness):
        with pytest.raises(ValueError, match="not found"):
            harness().switch_model("nope/nothing")

    async def test_without_model_interface_switching_is_unsupported(self, harness):
        agent = harness(creature_class="NarrowHarness")
        with pytest.raises(ExternalCreatureUnsupportedError, match="not supported"):
            agent.switch_model("fakeh/h-2")
        result = await ModelCommand().execute(
            "fakeh/h-2", UserCommandContext(agent=agent)
        )
        assert "not supported" in (result.error or "")
        assert agent.llm.model == "m1"

    def test_without_flags_a_normal_creature_may_use_the_bound_model(
        self, harness, monkeypatch
    ):
        harness()
        monkeypatch.setattr(
            model_mixin,
            "create_llm_from_profile_name",
            lambda name: ScriptedLLM([f"from {name}"]),
        )
        assert _plain().switch_model("fakeh/h-1") == "fakeh/h-1"
