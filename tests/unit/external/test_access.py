"""``external/access.py``: the model-selection rule read from backend flags."""

import sys

import pytest

from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.outputs.none import NoneOutput
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.errors import (
    ExternalBackendBindingError,
    ModelSelectionRestrictedError,
)
from kohakuterrarium.external import access
from kohakuterrarium.llm.profiles.backend_registry import package_backend
from kohakuterrarium.llm.profiles.resolve import list_all, resolve_controller_llm
from kohakuterrarium.testing.llm import ScriptedLLM

from tests.unit._fakes.package_backend import (
    echo_backend,
    install_backend_package,
    install_harness_package,
    kt_home,  # noqa: F401
)


def _io() -> dict:
    return {"input_module": NoneInput(), "output_module": NoneOutput()}


def _setup(kt_home, **flags):
    """A bound harness backend with ``flags``, an echo backend, both creatures."""
    module = install_harness_package(kt_home, **flags)
    install_backend_package(
        kt_home,
        "p",
        [echo_backend()],
        presets=[{"name": "e", "provider": "echo", "model": "m"}],
    )
    external = Agent(AgentConfig(name="ext"), llm="fakeh/h-1", **_io())
    plain = Agent(AgentConfig(name="plain"), llm=ScriptedLLM(["x"]), **_io())
    return external, plain, sys.modules[module]


def _profile(selector: str):
    return resolve_controller_llm({}, llm=selector)


class TestNoFlags:
    def test_nothing_is_restricted(self, kt_home):
        external, plain, _ = _setup(kt_home)
        for agent in (external, plain):
            for selector in ("fakeh/h-2", "echo/e"):
                access.check_model_selection(agent, _profile(selector))
                assert access.model_selectable(agent, _profile(selector).backend_type)

    def test_status_names_the_class_but_no_lock(self, kt_home):
        external, plain, _ = _setup(kt_home)
        class_id = package_backend("fakeh").creature_class
        assert access.selection_status(external) == {
            "creature_class": class_id,
            "locked_backend": None,
        }
        assert access.selection_status(plain) == {
            "creature_class": None,
            "locked_backend": None,
        }


class TestNormalizeCapabilities:
    def test_missing_or_invalid_means_fully_capable(self):
        assert access.normalize_capabilities(None) == {"history_edit": True}
        assert access.normalize_capabilities({}) == {"history_edit": True}
        assert access.normalize_capabilities("nonsense") == {"history_edit": True}

    def test_known_keys_coerced_to_bool_and_fresh_copy(self):
        raw = {"history_edit": 0}
        out = access.normalize_capabilities(raw)
        assert out == {"history_edit": False}
        out["history_edit"] = True
        assert raw["history_edit"] == 0

    def test_extra_flags_pass_through(self):
        assert access.normalize_capabilities({"history_edit": True, "other": 1}) == {
            "history_edit": True,
            "other": True,
        }


class TestHistoryEditCapability:
    def test_plain_agent_can_edit_history(self, kt_home):
        _, plain, _ = _setup(kt_home)
        assert access.supports_history_edit(plain) is True

    def test_external_without_interface_cannot(self, kt_home):
        external, _, _ = _setup(kt_home)
        assert access.supports_history_edit(external) is False

    def test_external_declaring_interface_can(self, kt_home):
        _, _, fakes = _setup(kt_home)
        editing = fakes.FakeHarness(AgentConfig(name="ed"), **_io())
        editing.interfaces = frozenset({"converse", "history_edit"})
        assert access.supports_history_edit(editing) is True


class TestExclusiveModels:
    def test_a_normal_creature_is_refused(self, kt_home):
        _, plain, _ = _setup(kt_home, exclusive_models=True)
        class_id = package_backend("fakeh").creature_class
        with pytest.raises(ModelSelectionRestrictedError) as info:
            access.check_model_selection(plain, _profile("fakeh/h-2"))
        message = str(info.value)
        assert "Models of backend 'fakeh' can only be used by" in message
        assert class_id in message and "'plain'" in message
        assert isinstance(info.value, ExternalBackendBindingError)
        assert isinstance(info.value, ValueError)
        assert not access.model_selectable(plain, "fakeh")

    def test_a_creature_of_the_class_may_select_them(self, kt_home):
        external, _, _ = _setup(kt_home, exclusive_models=True)
        access.check_model_selection(external, _profile("fakeh/h-2"))

    def test_another_external_class_is_refused(self, kt_home):
        external, _, fakes = _setup(kt_home, exclusive_models=True)
        other = fakes.NarrowHarness(AgentConfig(name="narrow"), **_io())
        with pytest.raises(ModelSelectionRestrictedError, match="can only be used"):
            access.check_model_selection(other, _profile("fakeh/h-1"))

    def test_it_does_not_lock_the_creature(self, kt_home):
        external, _, _ = _setup(kt_home, exclusive_models=True)
        access.check_model_selection(external, _profile("echo/e"))
        assert access.selection_status(external)["locked_backend"] is None


class TestLockedCreature:
    def test_the_creature_may_select_only_that_backend(self, kt_home):
        external, _, _ = _setup(kt_home, locked_creature=True)
        access.check_model_selection(external, _profile("fakeh/h-2"))
        with pytest.raises(ModelSelectionRestrictedError) as info:
            access.check_model_selection(external, _profile("echo/e"))
        message = str(info.value)
        assert "can only use models of backend 'fakeh'" in message
        assert "'echo/e'" in message
        assert not access.model_selectable(external, "echo")
        assert access.model_selectable(external, "fakeh")

    def test_status_reports_the_lock(self, kt_home):
        external, _, _ = _setup(kt_home, locked_creature=True)
        assert access.selection_status(external)["locked_backend"] == "fakeh"

    def test_normal_creatures_are_not_affected(self, kt_home):
        _, plain, _ = _setup(kt_home, locked_creature=True)
        access.check_model_selection(plain, _profile("fakeh/h-2"))
        access.check_model_selection(plain, _profile("echo/e"))
        assert access.selection_status(plain)["locked_backend"] is None

    def test_a_creature_of_another_class_is_not_locked(self, kt_home):
        _, _, fakes = _setup(kt_home, locked_creature=True)
        other = fakes.NarrowHarness(AgentConfig(name="narrow"), **_io())
        access.check_model_selection(other, _profile("echo/e"))
        assert access.selection_status(other) == {
            "creature_class": None,
            "locked_backend": None,
        }

    def test_an_unimportable_locked_class_locks_nothing(self, kt_home):
        external, _, _ = _setup(kt_home)
        install_harness_package(
            kt_home,
            package="broken-pkg",
            name="brokenh",
            creature_class="Missing",
            locked_creature=True,
        )
        access.check_model_selection(external, _profile("echo/e"))
        assert access.selection_status(external)["locked_backend"] is None


class TestSelectableEntries:
    ROWS = [
        {"name": "h-1", "backend_type": "fakeh"},
        {"name": "e", "backend_type": "echo"},
        {"name": "o", "backend_type": "openai"},
    ]

    def _names(self, agent) -> list[str]:
        return [r["name"] for r in access.selectable_entries(agent, self.ROWS)]

    def test_no_flags_keep_every_row(self, kt_home):
        external, plain, _ = _setup(kt_home)
        assert self._names(external) == self._names(plain) == ["h-1", "e", "o"]
        assert access.selectable_entries(None, self.ROWS) == self.ROWS

    def test_exclusive_hides_the_backend_from_other_creatures(self, kt_home):
        external, plain, _ = _setup(kt_home, exclusive_models=True)
        assert self._names(plain) == ["e", "o"]
        assert self._names(external) == ["h-1", "e", "o"]

    def test_locked_keeps_only_the_backend(self, kt_home):
        external, plain, _ = _setup(kt_home, locked_creature=True)
        assert self._names(external) == ["h-1"]
        assert self._names(plain) == ["h-1", "e", "o"]


class TestRowSelectable:
    @pytest.mark.parametrize("flag", [None, "exclusive_models", "locked_creature"])
    def test_payloads_give_the_same_answer_as_the_agent(self, kt_home, flag):
        external, plain, _ = _setup(kt_home, **({flag: True} if flag else {}))
        rows = list_all()
        kept = []
        for agent in (external, plain):
            status = access.selection_status(agent)
            by_payload = [r for r in rows if access.row_selectable(r, status)]
            assert by_payload and by_payload == access.selectable_entries(agent, rows)
            kept.append(len(by_payload) == len(rows))
        assert (
            kept
            == {
                None: [True, True],
                "exclusive_models": [True, False],
                "locked_creature": [False, True],
            }[flag]
        )
