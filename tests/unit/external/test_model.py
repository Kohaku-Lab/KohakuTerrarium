"""``external/model.py``: model identity, switching and the KT compaction default."""

import sys
from dataclasses import replace

import pytest

from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.outputs.none import NoneOutput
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
from kohakuterrarium.external.handle import ExternalModelHandle
from kohakuterrarium.llm.profiles.backend_registry import load_creature_class
from kohakuterrarium.modules.plugin import ModelIdentity, PluginContext
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.testing.llm import ScriptedLLM

from tests.unit._fakes.package_backend import (
    echo_backend,
    install_backend_package,
    install_harness_package,
    kt_home,  # noqa: F401
)
from tests.unit.external.conftest import build


def _io() -> dict:
    return {"input_module": NoneInput(), "output_module": NoneOutput()}


def _harness(kt_home, selector: str = "fakeh/h-1", **install):
    module = install_harness_package(kt_home, **install)
    agent = Agent(AgentConfig(name="ext"), llm=selector, **_io())
    return agent, sys.modules[module]


class TestIdentity:
    def test_selected_profile_becomes_the_handle(self, kt_home):
        agent, fakes = _harness(kt_home)
        assert isinstance(agent.llm, ExternalModelHandle)
        assert agent.llm.model == "m1"
        assert agent.llm_profile.name == "h-1"
        assert agent.controller.llm is agent.llm
        assert agent.subagent_manager.llm is agent.llm
        assert fakes.HarnessProvider.built == []
        assert PluginContext(_host_agent=agent).model_identity == ModelIdentity(
            provider="fakeh",
            provider_name="fakeh",
            preset="h-1",
            model="m1",
            selected_variations={},
        )

    def test_explicit_model_of_another_backend_is_refused(self, kt_home):
        install_harness_package(kt_home)
        install_backend_package(
            kt_home,
            "p",
            [echo_backend()],
            presets=[{"name": "e", "provider": "echo", "model": "m"}],
        )
        harness = load_creature_class("fakeh")
        with pytest.raises(ExternalBackendBindingError, match="not a model"):
            harness(AgentConfig(name="ext"), llm="echo/e", **_io())

    def test_a_provider_instance_is_refused(self, kt_home):
        _, fakes = _harness(kt_home)
        with pytest.raises(ExternalBackendBindingError, match="provider instance"):
            fakes.FakeHarness(AgentConfig(name="ext"), llm=ScriptedLLM(["x"]), **_io())

    def test_an_unbound_default_model_is_ignored(self):
        creature, _ = build()
        assert creature.llm.model == "" and creature.llm_identifier() == ""
        assert PluginContext(_host_agent=creature).model_identity == ModelIdentity()

    def test_compaction_is_off_and_the_command_says_so(self):
        creature, _ = build()
        assert creature.compact_manager is None
        assert creature._build_compact_llm(None) is creature.llm

    async def test_compact_command_answers_not_configured(self):
        creature, _ = build()
        async with creature:
            result = await CompactCommand().execute(
                "", UserCommandContext(agent=creature)
            )
        assert result.error == "Compaction not configured."


class TestSwitch:
    async def test_switch_within_the_backend_goes_to_set_model(self, kt_home):
        agent, _ = _harness(kt_home)
        async with agent:
            assert agent.switch_model("fakeh/h-2") == "fakeh/h-2"
            assert agent.llm.model == "m2" and agent.llm_identifier() == "fakeh/h-2"
            assert agent.models == []
            await agent.run("go")
        [(model, options)] = agent.models
        assert model == "m2"
        assert options["identifier"] == "fakeh/h-2"
        assert options["backend_type"] == "fakeh"

    def test_variation_only_switch_captures_a_detached_identity(
        self, kt_home, monkeypatch
    ):
        agent, _ = _harness(kt_home)
        ctx = PluginContext(_host_agent=agent)
        before = ctx.model_identity
        profile = replace(agent.llm.profile, selected_variations={"reasoning": "high"})
        monkeypatch.setattr(
            "kohakuterrarium.external.model.resolve_controller_llm",
            lambda *args, **kwargs: profile,
        )
        agent.switch_model("fakeh/h-1@reasoning=high")
        profile.selected_variations.clear()
        assert ctx.model_identity.model == before.model
        assert ctx.model_identity.selected_variations == {"reasoning": "high"}
        assert before.selected_variations == {}

    async def test_failed_set_model_restores_the_previous_model(self, kt_home):
        agent, _ = _harness(kt_home)
        ctx = PluginContext(_host_agent=agent)
        before = ctx.model_identity

        async def refuse(model, options):
            raise RuntimeError("model unavailable")

        agent.set_model = refuse
        async with agent:
            agent.switch_model("fakeh/h-2")
            assert ctx.model_identity.preset == "h-2"
            with pytest.raises(TurnError, match="model unavailable"):
                await agent.run("go")
        assert agent.llm.model == "m1" and agent.llm_identifier() == "fakeh/h-1"
        assert ctx.model_identity == before

    async def test_without_flags_another_backend_goes_to_set_model(self, kt_home):
        agent, _ = _harness(kt_home)
        _install_echo(kt_home)
        async with agent:
            assert agent.switch_model("echo/e") == "echo/e"
            await agent.run("go")
        [(model, options)] = agent.models
        assert (model, options["backend_type"]) == ("m", "echo")

    def test_locked_creature_refuses_another_backend(self, kt_home):
        agent, _ = _harness(kt_home, locked_creature=True)
        _install_echo(kt_home)
        with pytest.raises(
            ModelSelectionRestrictedError, match="can only use models of backend"
        ):
            agent.switch_model("echo/e")
        assert agent.llm.model == "m1" and agent._pending_model is None
        listing = ModelCommand()._list_models(UserCommandContext(agent=agent))
        assert "fakeh/h-2" in listing.output and "echo/e" not in listing.output
        plain = Agent(AgentConfig(name="plain"), llm=ScriptedLLM(["x"]), **_io())
        listing = ModelCommand()._list_models(UserCommandContext(agent=plain))
        assert "echo/e" in listing.output
        assert agent.switch_model("fakeh/h-2") == "fakeh/h-2"

    def test_unknown_model_is_a_value_error(self, kt_home):
        agent, _ = _harness(kt_home)
        with pytest.raises(ValueError, match="not found"):
            agent.switch_model("nope/nothing")

    async def test_without_model_interface_switching_is_unsupported(self, kt_home):
        agent, _ = _harness(kt_home, creature_class="NarrowHarness")
        with pytest.raises(ExternalCreatureUnsupportedError, match="not supported"):
            agent.switch_model("fakeh/h-2")
        result = await ModelCommand().execute(
            "fakeh/h-2", UserCommandContext(agent=agent)
        )
        assert "not supported" in (result.error or "")
        assert agent.llm.model == "m1"

    def test_without_flags_a_normal_creature_reaches_provider_construction(
        self, kt_home, monkeypatch
    ):
        install_harness_package(kt_home)
        agent = Agent(AgentConfig(name="plain"), llm=ScriptedLLM(["x"]), **_io())
        built = []
        monkeypatch.setattr(
            model_mixin,
            "create_llm_from_profile_name",
            lambda name: built.append(name) or ScriptedLLM(["y"]),
        )
        assert agent.switch_model("fakeh/h-1") == "fakeh/h-1"
        assert built == ["fakeh/h-1"]

    def test_exclusive_models_refuse_a_normal_creature_first(self, kt_home):
        install_harness_package(kt_home, exclusive_models=True)
        agent = Agent(AgentConfig(name="plain"), llm=ScriptedLLM(["x"]), **_io())
        result = ModelCommand()._switch_model(
            "fakeh/h-1", UserCommandContext(agent=agent)
        )
        assert "can only be used by" in (result.error or "")
        with pytest.raises(ModelSelectionRestrictedError, match="can only be used"):
            agent.switch_model("fakeh/h-1")
        assert isinstance(agent.llm, ScriptedLLM)


def _install_echo(kt_home) -> None:
    install_backend_package(
        kt_home,
        "p",
        [echo_backend(credentials="none")],
        presets=[{"name": "e", "provider": "echo", "model": "m"}],
    )
