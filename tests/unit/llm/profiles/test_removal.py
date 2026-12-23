"""Unit tests for :mod:`kohakuterrarium.llm.profiles.removal`."""

import pytest

from kohakuterrarium import validate
from kohakuterrarium.bootstrap.llm import create_llm_provider
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import ProviderMissingError
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.presets.store import (
    get_child_models,
    get_subagent_models,
    load_presets,
)
from kohakuterrarium.llm.profiles import backends as backends_mod
from kohakuterrarium.llm.profiles.api_keys import get_api_key, save_api_key
from kohakuterrarium.llm.profiles.backends import (
    load_backends,
    load_yaml_store,
    save_yaml_store,
)
from kohakuterrarium.llm.profiles.removal import (
    DeletedProvider,
    ModelUse,
    delete_backend,
    presets_of,
)
from kohakuterrarium.llm.profiles.resolve import (
    get_default_model,
    get_profile,
    list_all,
    resolve_controller_llm,
    save_backend,
)
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.subagent.model_resolve import resolve_subagent_llm
from kohakuterrarium.studio.identity.llm.default import resolve_and_set_default
from kohakuterrarium.testing.llm import ScriptedLLM

URL = "http://127.0.0.1:9/v1"
ACME = LLMBackend("acme", "openai", URL)


@pytest.fixture(autouse=True)
def store():
    """``acme`` and ``other`` share a preset name; settings name both."""
    save_yaml_store(
        {
            "default_model": "acme/fast@effort=low",
            "backends": {
                name: {"backend_type": "openai", "base_url": URL}
                for name in ("acme", "other")
            },
            "presets": {
                "acme": {
                    "fast": {
                        "model": "m1",
                        "variation_groups": {
                            "effort": {"low": {"reasoning_effort": "low"}}
                        },
                    },
                    "big": {"model": "m2"},
                },
                "other": {"fast": {"model": "m1"}},
            },
            "subagent_models": {"explore": "acme/big", "critic": "other/fast"},
            "child_models": {"default": "big", "@pkg/a": "other/fast"},
        }
    )
    save_api_key("acme", "k-acme")
    save_api_key("other", "k-other")


def test_the_provider_its_presets_and_what_named_them_go_in_one_write(monkeypatch):
    writes = []
    write = backends_mod.write_profile_bytes
    monkeypatch.setattr(
        backends_mod,
        "write_profile_bytes",
        lambda path, content: (writes.append(path), write(path, content)),
    )
    gem = ModelUse("gem", "Amber", "acme/fast")
    deleted = delete_backend(
        "acme", presets=True, uses=[gem, ModelUse("gem", "Jade", "other/fast")]
    )
    assert len(writes) == 1
    assert deleted == DeletedProvider(
        "acme",
        presets=("acme/fast", "acme/big"),
        without_model=(
            ModelUse("default", "", "acme/fast@effort=low"),
            ModelUse("subagent", "explore", "acme/big"),
            ModelUse("child", "default", "big"),
            gem,
        ),
    )
    assert list(load_presets()) == [("other", "fast")]
    assert "acme" not in load_backends() and not get_api_key("acme")
    assert get_api_key("other") == "k-other"
    assert "default_model" not in load_yaml_store()
    assert get_subagent_models() == {"critic": "other/fast"}
    assert get_child_models() == {"@pkg/a": "other/fast"}


def test_presets_that_stay_wait_for_a_provider_of_that_name():
    before = load_yaml_store()
    deleted = delete_backend("acme")
    assert deleted.presets == ()
    assert deleted.kept_presets == ("acme/fast", "acme/big")
    assert [use.kind for use in deleted.without_model] == [
        "default",
        "subagent",
        "child",
    ]
    after = load_yaml_store()
    assert after["presets"]["acme"].keys() == before["presets"]["acme"].keys()
    for setting in ("default_model", "subagent_models", "child_models"):
        assert after[setting] == before[setting]
    rows = {(e["provider"], e["name"]): e for e in list_all()}
    assert rows["acme", "fast"]["provider_missing"]
    assert not rows["acme", "fast"]["available"]
    assert presets_of("acme") == ["big", "fast"]

    save_backend(ACME)
    assert get_profile("acme/fast").base_url == URL
    assert get_default_model() == "acme/fast@effort=low"


def test_a_name_that_two_providers_have_means_the_one_that_is_there():
    with pytest.raises(ValueError, match="multiple providers"):
        resolve_controller_llm({}, llm="fast")
    delete_backend("acme")
    assert resolve_controller_llm({}, llm="fast").provider == "other"
    assert resolve_controller_llm({"model": "m1"}).provider == "other"


def test_a_setting_that_still_finds_a_model_is_left_alone():
    """The bare name goes on to the preset another provider has."""
    data = load_yaml_store()
    data["subagent_models"] = {"explore": "fast"}
    del data["presets"]["other"]
    save_yaml_store(data)
    data["presets"]["deepseek"] = {"fast": {"model": "m1"}}
    data["presets"]["acme"]["only"] = {"model": "m3"}
    data["subagent_models"] = {"explore": "only", "critic": "deepseek/fast"}
    save_yaml_store(data)
    deleted = delete_backend("acme", presets=True)
    assert [use.name for use in deleted.without_model if use.kind == "subagent"] == [
        "explore"
    ]
    assert get_subagent_models() == {"critic": "deepseek/fast"}


def test_a_catalog_provider_goes_back_to_its_own_settings():
    save_yaml_store(
        {
            "default_model": "deepseek/mine",
            "backends": {"deepseek": {"backend_type": "openai", "base_url": URL}},
            "presets": {"deepseek": {"mine": {"model": "m"}}},
        }
    )
    assert delete_backend("deepseek") == DeletedProvider("deepseek")
    assert get_profile("deepseek/mine").base_url not in ("", URL)


def test_a_provider_known_only_from_old_presets_can_go():
    legacy = {"model": "m", "provider": "relay", "base_url": URL}
    save_yaml_store({"presets": {"old": legacy}})
    assert "relay" in load_backends()
    assert delete_backend("relay").kept_presets == ("relay/old",)
    assert "relay" not in load_backends()


class TestUsingAModelWhoseProviderIsGone:
    WHY = "provider 'acme' of the model 'acme/big' is gone"

    @pytest.fixture(autouse=True)
    def gone(self, store):
        data = load_yaml_store()
        save_yaml_store({**data, "default_model": "acme/big"})
        delete_backend("acme")

    @pytest.mark.real_llm_provider
    @pytest.mark.parametrize("named", ["config", "argument", "default"])
    def test_a_creature_says_which_provider_is_gone(self, named):
        config = AgentConfig(name="a")
        if named == "config":
            config.llm_profile = "acme/big"
        with pytest.raises(ProviderMissingError, match=self.WHY):
            create_llm_provider(config, "acme/big" if named == "argument" else None)
        save_backend(ACME)
        save_api_key("acme", "k")
        again = create_llm_provider(config)
        assert isinstance(again, OpenAIProvider) and again.config.model == "m2"

    @pytest.mark.real_llm_provider
    def test_a_deleted_preset_is_not_taken_for_no_choice_at_all(self):
        delete_backend("other", presets=True)
        config = AgentConfig(name="a", llm_profile="other/fast")
        with pytest.raises(ValueError, match="not found: other/fast"):
            create_llm_provider(config)

    @pytest.mark.parametrize("selector", ["acme/big", None])
    def test_the_check_of_the_setup_says_so(self, selector):
        with pytest.raises(ProviderMissingError, match=self.WHY):
            validate.llm(selector)

    def test_it_cannot_become_the_default(self):
        identifier, error = resolve_and_set_default("acme/big")
        assert identifier == "" and self.WHY in error

    def test_a_sub_agent_does_not_ask_its_creatures_provider_for_it(self):
        parent = ScriptedLLM(["x"])
        with pytest.raises(ProviderMissingError, match=self.WHY):
            resolve_subagent_llm(parent, SubAgentConfig(name="explore"))
        # A raw id of the parent's provider that looks like the preset's name.
        assert resolve_subagent_llm(parent, SubAgentConfig(name="b", model="big"))
