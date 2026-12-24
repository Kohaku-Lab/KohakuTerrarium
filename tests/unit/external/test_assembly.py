"""Which class a model selection builds, and what a class may declare."""

import sys

import pytest

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.errors import ExternalBackendBindingError
from kohakuterrarium.external.assembly import ExternalCreature
from kohakuterrarium.external.binding import bound_creature_class
from kohakuterrarium.external.handle import ExternalModelHandle
from kohakuterrarium.llm.base import fork_llm
from kohakuterrarium.llm.deferred_provider import DeferredLLMProvider
from kohakuterrarium.llm.profiles.resolve import resolve_controller_llm
from kohakuterrarium.testing.external import ScriptedExternalCreature
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.llm_seam import real_llm_providers
from kohakuterrarium.utils.file.scope import FolderScope
from kohakuterrarium.utils.limits import Limits, under

from tests.unit._fakes.package_backend import (
    install_harness_package,
    kt_home,  # noqa: F401
)
from tests.unit.external.conftest import install_echo, silent


def _model(selector="fakeh/h-1"):
    return resolve_controller_llm({}, llm=selector)


@pytest.mark.parametrize(
    "named, select, bound",
    [
        (None, lambda: "fakeh/h-1", True),
        ("fakeh/h-2", lambda: None, True),
        (None, _model, True),
        (None, lambda: ExternalModelHandle(_model()), True),
        (None, lambda: "echo/e", False),
        ("fakeh/h-2", lambda: "echo/e", False),
        ("fakeh/h-2", lambda: ScriptedLLM(["x"]), False),
    ],
    ids=[
        "selector",
        "model of the config",
        "profile",
        "handle of another creature",
        "unbound backend",
        "selector over the config",
        "provider instance",
    ],
)
def test_the_selected_model_names_the_class(kt_home, named, select, bound):
    module = install_harness_package(kt_home)
    install_echo(kt_home)
    config = AgentConfig(name="a", **({"llm_profile": named} if named else {}))
    cls = bound_creature_class(config, select())
    assert cls is (sys.modules[module].FakeHarness if bound else None)


async def test_a_bound_model_builds_its_class_and_never_a_provider(kt_home):
    module = install_harness_package(kt_home)
    agent = await Agent.build(AgentConfig(name="a"), llm="fakeh/h-2", io="headless")
    fakes = sys.modules[module]
    assert type(agent) is fakes.FakeHarness and agent.llm.model == "m2"
    assert agent.llm_identifier() == "fakeh/h-2"
    assert fakes.HarnessProvider.built == []
    # A class chosen by the caller stays; so does a model of no harness.
    chosen = ScriptedExternalCreature(AgentConfig(name="a"), **silent())
    assert type(chosen) is ScriptedExternalCreature
    plain = Agent(AgentConfig(name="a"), llm=ScriptedLLM(["x"]), **silent())
    assert type(plain) is Agent
    with pytest.raises(ExternalBackendBindingError, match="not a model of a backend"):
        ScriptedExternalCreature(
            AgentConfig(name="a", llm_profile="fakeh/h-2"), **silent()
        )


@pytest.mark.parametrize(
    "creature_class, reason",
    [("Missing", "Class not found"), ("NotACreature", "not an ExternalCreature")],
)
def test_a_broken_binding_fails(kt_home, creature_class, reason):
    install_harness_package(kt_home, creature_class=creature_class)
    with pytest.raises(ExternalBackendBindingError, match=reason):
        Agent(AgentConfig(name="a"), llm="fakeh/h-1", **silent())


def test_a_lenient_build_with_a_broken_binding_keeps_the_history_reachable(kt_home):
    install_harness_package(kt_home, creature_class="Missing")
    with real_llm_providers():
        agent = Agent(AgentConfig(name="a"), llm="fakeh/h-1", strict=False, **silent())
    assert type(agent) is Agent and isinstance(agent.llm, DeferredLLMProvider)
    assert "runs its own creature" in agent.llm.reason


def test_an_account_that_may_not_run_commands_gets_no_harness(kt_home):
    install_harness_package(kt_home)
    bound = AgentConfig(name="a", llm_profile="fakeh/h-1")
    with under(Limits(FolderScope)):
        with pytest.raises(ExternalBackendBindingError, match="runs commands"):
            Agent(bound, **silent())
        with real_llm_providers():
            assert type(Agent(bound, strict=False, **silent())) is Agent


@pytest.mark.parametrize(
    "ask",
    [
        lambda handle: handle.chat_complete([]),
        lambda handle: anext(handle.chat([{"role": "user", "content": "x"}])),
        fork_llm,
        lambda handle: handle.with_model("other"),
    ],
    ids=["answer", "stream", "sub-agent", "sub-agent of another model"],
)
async def test_the_handle_of_a_harness_is_never_a_model(kt_home, ask):
    install_harness_package(kt_home)
    handle = ExternalModelHandle(_model(), "bot")
    with pytest.raises(ExternalBackendBindingError, match="'bot'"):
        await ask(handle)


@pytest.mark.parametrize(
    "declared, reason",
    [
        ({"converse", "telepathy"}, "unknown interfaces"),
        ({"tools"}, "converse"),
        ({"converse", "steer"}, "steer"),
        ({"converse", "interrupt"}, "interrupt_turn"),
        ({"converse", "resume"}, "harness_state"),
        ({"converse", "model"}, "set_model"),
        ({"converse", "history_edit"}, "regenerate_last_response"),
    ],
    ids=lambda value: "+".join(sorted(value)) if isinstance(value, set) else "",
)
def test_a_class_implements_what_it_declares(declared, reason):
    with pytest.raises(TypeError, match=reason):
        type("Bad", (ExternalCreature,), {"interfaces": frozenset(declared)})
