"""``llm/profiles/access.py``: the model-selection rule read from backend flags."""

import sys

import pytest

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.errors import ModelSelectionRestrictedError
from kohakuterrarium.llm.profiles import access
from kohakuterrarium.llm.profiles.backend_registry import package_backend
from kohakuterrarium.llm.profiles.resolve import list_all, resolve_controller_llm
from kohakuterrarium.testing.llm import ScriptedLLM

from tests.unit._fakes.package_backend import (
    install_harness_package,
    kt_home,  # noqa: F401
)
from tests.unit.external.conftest import install_echo, silent


@pytest.fixture
def creatures(kt_home):
    """Install a bound backend with flags; build one creature of every sort."""

    def install(**flags):
        module = install_harness_package(kt_home, **flags)
        install_echo(kt_home)
        classes = sys.modules
        bound = Agent(AgentConfig(name="bound"), llm="fakeh/h-1", **silent())
        other = classes[module].NarrowHarness(AgentConfig(name="other"), **silent())
        plain = Agent(AgentConfig(name="plain"), llm=ScriptedLLM(["x"]), **silent())
        return {"bound": bound, "other": other, "plain": plain}

    return install


def _model(selector: str):
    return resolve_controller_llm({}, llm=selector)


BOTH = {"fakeh/h-2", "echo/e"}


@pytest.mark.parametrize(
    "flag, selectable, locked",
    [
        (None, {"bound": BOTH, "other": BOTH, "plain": BOTH}, None),
        (
            "exclusive_models",
            {"bound": BOTH, "other": {"echo/e"}, "plain": {"echo/e"}},
            None,
        ),
        (
            "locked_creature",
            {"bound": {"fakeh/h-2"}, "other": BOTH, "plain": BOTH},
            "fakeh",
        ),
    ],
    ids=["no flag", "exclusive models", "locked creature"],
)
def test_every_question_about_a_model_has_one_answer(
    creatures, flag, selectable, locked
):
    agents = creatures(**({flag: True} if flag else {}))
    rows = list_all()
    for name, agent in agents.items():
        accepted = set()
        for selector in BOTH:
            try:
                access.check_model_selection(agent, _model(selector))
            except ModelSelectionRestrictedError:
                continue
            accepted.add(selector)
        assert accepted == selectable[name], name

        backends = {_model(selector).backend_type for selector in accepted}
        listed = access.selectable_entries(agent, rows)
        assert {r["backend_type"] for r in listed} & {"fakeh", "echo"} == backends
        status = access.selection_status(agent)
        assert listed == [r for r in rows if access.row_selectable(r, status)]
        for backend in ("fakeh", "echo"):
            assert access.model_selectable(agent, backend) == (backend in backends)

        of_class = name == "bound"
        class_id = package_backend("fakeh").creature_class
        assert status["creature_class"] == (class_id if of_class else None)
        assert status["locked_backend"] == (locked if of_class else None)


def test_a_refusal_names_the_creature_and_what_it_may_use(creatures):
    agents = creatures(exclusive_models=True, locked_creature=True)
    with pytest.raises(ModelSelectionRestrictedError) as locked:
        access.check_model_selection(agents["bound"], _model("echo/e"))
    assert "'bound'" in str(locked.value) and "'fakeh'" in str(locked.value)
    with pytest.raises(ModelSelectionRestrictedError) as exclusive:
        access.check_model_selection(agents["plain"], _model("fakeh/h-2"))
    assert "'plain'" in str(exclusive.value)
    assert package_backend("fakeh").creature_class in str(exclusive.value)


def test_an_unimportable_locked_class_locks_nothing(kt_home, creatures):
    agents = creatures()
    install_harness_package(
        kt_home,
        package="broken-pkg",
        name="brokenh",
        creature_class="Missing",
        locked_creature=True,
    )
    access.check_model_selection(agents["bound"], _model("echo/e"))
    assert access.selection_status(agents["bound"])["locked_backend"] is None


def test_history_is_edited_unless_a_harness_owns_it(creatures):
    agents = creatures()
    assert access.supports_history_edit(agents["plain"])
    assert not access.supports_history_edit(agents["bound"])
    agents["bound"].interfaces = frozenset({"converse", "history_edit"})
    assert access.supports_history_edit(agents["bound"])


@pytest.mark.parametrize(
    "raw, capabilities",
    [
        (None, {"history_edit": True, "become_two": True}),
        ({}, {"history_edit": True, "become_two": True}),
        ("nonsense", {"history_edit": True, "become_two": True}),
        (
            {"history_edit": 0, "other": 1},
            {"history_edit": False, "other": True, "become_two": False},
        ),
        (
            {"history_edit": True, "become_two": False},
            {"history_edit": True, "become_two": False},
        ),
    ],
    ids=str,
)
def test_unusable_capabilities_mean_a_capable_creature(raw, capabilities):
    assert access.normalize_capabilities(raw) == capabilities
