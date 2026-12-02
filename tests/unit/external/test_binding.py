"""``external/binding.py`` and the class choice ``Agent(...)`` makes from it."""

import sys

import pytest

from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.outputs.none import NoneOutput
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.errors import ExternalBackendBindingError
from kohakuterrarium.external import binding
from kohakuterrarium.external.assembly import ExternalCreature
from kohakuterrarium.external.handle import ExternalModelHandle
from kohakuterrarium.llm.deferred_provider import DeferredLLMProvider
from kohakuterrarium.llm.profiles.resolve import resolve_controller_llm
from kohakuterrarium.testing.external import ScriptedExternalCreature
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.llm_seam import real_llm_providers

from tests.unit._fakes.package_backend import (
    echo_backend,
    install_backend_package,
    install_harness_package,
    kt_home,  # noqa: F401
)


def _io() -> dict:
    return {"input_module": NoneInput(), "output_module": NoneOutput()}


class TestBoundCreatureClass:
    def test_no_bound_backend_skips_profile_resolution(self, kt_home, monkeypatch):
        install_backend_package(kt_home, "p", [echo_backend()])

        def boom(*args, **kwargs):
            raise AssertionError("profile resolution must be skipped")

        monkeypatch.setattr(binding, "resolve_controller_llm", boom)
        assert binding.bound_creature_class(AgentConfig(name="a"), "x/y") is None

    def test_selector_of_a_bound_backend_names_its_class(self, kt_home):
        module = install_harness_package(kt_home)
        cls = binding.bound_creature_class(AgentConfig(name="a"), "fakeh/h-1")
        assert cls is sys.modules[module].FakeHarness

    def test_config_named_model_and_profile_object_select_too(self, kt_home):
        module = install_harness_package(kt_home)
        named = AgentConfig(name="a", llm_profile="fakeh/h-2")
        assert binding.bound_creature_class(named) is sys.modules[module].FakeHarness
        profile = resolve_controller_llm({}, llm="fakeh/h-1")
        assert binding.bound_creature_class(AgentConfig(name="a"), profile) is (
            sys.modules[module].FakeHarness
        )

    def test_provider_instance_and_unbound_backend_select_nothing(self, kt_home):
        install_harness_package(kt_home)
        install_backend_package(
            kt_home,
            "p",
            [echo_backend()],
            presets=[{"name": "e", "provider": "echo", "model": "m"}],
        )
        cfg = AgentConfig(name="a")
        assert binding.bound_creature_class(cfg, ScriptedLLM(["x"])) is None
        assert binding.bound_creature_class(cfg, "echo/e") is None

    def test_import_failure_is_a_binding_error(self, kt_home):
        install_harness_package(kt_home, creature_class="Missing")
        with pytest.raises(ExternalBackendBindingError, match="Class not found"):
            binding.bound_creature_class(AgentConfig(name="a"), "fakeh/h-1")

    def test_handle_selects_its_own_profile(self, kt_home):
        install_harness_package(kt_home)
        profile = resolve_controller_llm({}, llm="fakeh/h-1")
        handle = ExternalModelHandle(profile)
        assert binding.selected_profile(AgentConfig(name="a"), handle) is profile


class TestAgentConstructionDispatch:
    def test_plain_agent_builds_the_bound_class(self, kt_home):
        module = install_harness_package(kt_home)
        agent = Agent(AgentConfig(name="a"), llm="fakeh/h-1", **_io())
        assert type(agent) is sys.modules[module].FakeHarness
        assert isinstance(agent.llm, ExternalModelHandle)
        assert agent.llm_identifier() == "fakeh/h-1"
        assert sys.modules[module].HarnessProvider.built == []

    async def test_build_and_default_model_dispatch(self, kt_home, monkeypatch):
        module = install_harness_package(kt_home)
        agent = await Agent.build(AgentConfig(name="a"), llm="fakeh/h-2", io="headless")
        assert type(agent) is sys.modules[module].FakeHarness
        assert agent.llm.model == "m2"

    def test_unbound_model_builds_a_plain_agent(self, kt_home):
        install_harness_package(kt_home)
        agent = Agent(AgentConfig(name="a"), llm=ScriptedLLM(["x"]), **_io())
        assert type(agent) is Agent

    def test_explicit_subclass_is_never_redirected(self, kt_home):
        install_harness_package(kt_home)
        agent = ScriptedExternalCreature(AgentConfig(name="a"), **_io())
        assert type(agent) is ScriptedExternalCreature

    def test_binding_to_a_non_creature_class_fails(self, kt_home):
        install_harness_package(kt_home, creature_class="NotACreature")
        with pytest.raises(
            ExternalBackendBindingError, match="not an ExternalCreature"
        ):
            Agent(AgentConfig(name="a"), llm="fakeh/h-1", **_io())

    def test_lenient_build_with_a_broken_binding_keeps_history_reachable(self, kt_home):
        install_harness_package(kt_home, creature_class="Missing")
        with pytest.raises(ExternalBackendBindingError):
            Agent(AgentConfig(name="a"), llm="fakeh/h-1", **_io())
        with real_llm_providers():
            agent = Agent(AgentConfig(name="a"), llm="fakeh/h-1", strict=False, **_io())
        assert type(agent) is Agent
        assert isinstance(agent.llm, DeferredLLMProvider)
        assert "runs its own creature" in agent.llm.reason

    def test_dispatched_instance_is_an_external_creature(self, kt_home):
        install_harness_package(kt_home)
        agent = Agent(AgentConfig(name="a"), llm="fakeh/h-1", **_io())
        assert isinstance(agent, ExternalCreature) and isinstance(agent, Agent)

    def test_backend_binds_class(self, kt_home):
        module = install_harness_package(kt_home)
        assert binding.backend_binds_class("fakeh", object) is False
        fakes = sys.modules[module]
        assert binding.backend_binds_class("fakeh", fakes.FakeHarness)
        assert not binding.backend_binds_class("fakeh", fakes.NarrowHarness)
        assert not binding.backend_binds_class("nothing", fakes.FakeHarness)
