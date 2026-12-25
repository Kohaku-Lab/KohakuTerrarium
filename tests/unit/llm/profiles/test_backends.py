"""The providers of a KT: its own, the user's, those of packages and of old files."""

import os
import shutil
import sys

import pytest

from kohakuterrarium.llm.profiles.backends import (
    clear_remote_backends,
    legacy_provider_from_data,
    load_backends,
    load_yaml_store,
    save_yaml_store,
    set_remote_backend,
    validate_backend_type,
)
from kohakuterrarium.llm.profiles.resolve import get_profile, set_default_model
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.utils.file import atomic
from tests.unit._fakes.package_backend import echo_backend, install_backend_package


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(sys, "path", list(sys.path))
    return tmp_path / "llm_profiles.yaml"


class TestTheFile:
    @pytest.mark.parametrize("winerror, refusals", [(5, 1), (32, 1), (33, 1), (5, 999)])
    def test_a_file_in_use_is_tried_again_and_never_lost(
        self, store, monkeypatch, winerror, refusals
    ):
        save_yaml_store({"default_model": "old"})
        original = store.read_bytes()
        monkeypatch.setattr(atomic, "PATIENCE_SECONDS", 0.1)
        replace, tried = os.replace, []
        error = PermissionError("in use")
        error.winerror = winerror

        def busy(source, target):
            tried.append(target)
            if len(tried) <= refusals:
                raise error
            assert load_yaml_store() == {"default_model": "old"}
            replace(source, target)

        monkeypatch.setattr(os, "replace", busy)
        # Only Windows refuses for as long as another program holds the file.
        waits = os.name == "nt"
        if waits and refusals == 1:
            save_yaml_store({"default_model": "new"})
            assert load_yaml_store() == {"default_model": "new"}
        else:
            with pytest.raises(PermissionError) as caught:
                save_yaml_store({"default_model": "new"})
            assert caught.value is error
            assert store.read_bytes() == original
        assert (len(tried) > 1) == waits
        assert not list(store.parent.glob("*.kt-tmp"))

    def test_a_missing_or_broken_file_is_empty(self, store):
        assert load_yaml_store() == {}
        store.write_text("{ not: valid: yaml: ]", encoding="utf-8")
        assert load_yaml_store() == {}

    def test_a_variable_in_an_address_is_kept_as_written(self, monkeypatch):
        monkeypatch.setenv("KT_BE_HOST", "myhost.example")
        address = "${KT_BE_HOST}/v1"
        save_yaml_store({"backends": {"custom": {"base_url": address}}})
        assert load_backends()["custom"].base_url == address
        set_default_model("gpt-x")
        assert load_yaml_store()["backends"]["custom"]["base_url"] == address


@pytest.mark.parametrize(
    "name, kind, address, tools",
    [
        ("openai", "openai", "https://api.openai.com/v1", []),
        ("openrouter", "openai", "https://openrouter.ai/api/v1", []),
        ("anthropic", "anthropic", None, []),
        ("kimi-code", "anthropic", "https://api.kimi.com/coding/", []),
        ("glm-coding", "anthropic", "https://open.bigmodel.cn/api/anthropic", []),
        ("codex", "codex", None, ["image_gen"]),
        ("grok-subscription", "grok-subscription", "", ["grok_image_gen", "video_gen"]),
    ],
)
def test_the_providers_kt_knows(name, kind, address, tools):
    backend = load_backends()[name]
    assert backend.backend_type == kind
    assert address is None or backend.base_url == address
    assert (backend.provider_native_tools or []) == tools


def test_the_providers_of_the_user():
    own = {"backend_type": "openai", "base_url": "https://proxy.example/v1"}
    save_yaml_store(
        {
            "backends": {"mine": own, "ent": {**own, "provider_name": "codex"}},
            "profiles": {
                "old": {
                    "model": "m",
                    "provider": "openai",
                    "base_url": "https://openrouter.ai/api/v1",
                }
            },
        }
    )
    backends = load_backends()
    assert backends["mine"].base_url == own["base_url"]
    assert backends["mine"].provider_name == "mine"
    assert backends["ent"].provider_name == "codex"
    assert "openrouter" in backends
    save_yaml_store({"providers": {"alt": {"base_url": "u"}}})
    assert load_backends()["alt"].base_url == "u"


@pytest.mark.parametrize(
    "data, provider",
    [
        ({}, ""),
        ({"provider": "openrouter"}, "openrouter"),
        ({"provider": "anthropic"}, "anthropic"),
        ({"backend_type": "codex"}, "codex"),
        ({"backend_type": "grok-subscription"}, "grok-subscription"),
        ({"base_url": "https://api.anthropic.com"}, "anthropic"),
        ({"base_url": "https://openrouter.ai/api/v1"}, "openrouter"),
        ({"base_url": "https://generativelanguage.googleapis.com/v1beta"}, "gemini"),
        ({"base_url": "https://api.openai.com/v1"}, "openai"),
        ({"base_url": "https://api.mimo.test"}, "mimo"),
        ({"base_url": "https://api.kimi.com/coding/"}, "kimi-code"),
        (
            {"provider": "anthropic", "base_url": "https://api.kimi.com/coding/"},
            "kimi-code",
        ),
        ({"base_url": "https://open.bigmodel.cn/api/anthropic"}, "glm-coding"),
        (
            {
                "provider": "anthropic",
                "base_url": "https://open.bigmodel.cn/api/anthropic",
            },
            "glm-coding",
        ),
        ({"api_key_env": "OPENROUTER_API_KEY"}, "openrouter"),
        ({"api_key_env": "KIMI_CODE_API_KEY"}, "kimi-code"),
        ({"api_key_env": "GLM_CODING_API_KEY"}, "glm-coding"),
    ],
)
def test_the_provider_an_old_profile_meant(data, provider):
    assert legacy_provider_from_data(data) == provider


@pytest.mark.parametrize(
    "written, kind",
    [
        ("openai", "openai"),
        ("anthropic", "anthropic"),
        ("codex-oauth", "codex"),
        ("", "openai"),
        ("ollama", None),
    ],
)
def test_the_kinds_of_provider(written, kind):
    if kind:
        assert validate_backend_type(written) == kind
        return
    with pytest.raises(ValueError, match="Unsupported backend_type"):
        validate_backend_type(written)


class TestPackages:
    def test_a_provider_comes_and_goes_with_its_package(self, store):
        install_backend_package(
            store.parent, "p", [echo_backend(), echo_backend("gemini")]
        )
        assert validate_backend_type("echo") == "echo"
        assert load_backends()["echo"].backend_type == "echo"
        assert load_backends()["gemini"].backend_type == "openai"
        own = {"backends": {"echo": {"backend_type": "echo", "base_url": "u"}}}
        save_yaml_store(own)
        assert load_backends()["echo"].base_url == "u"
        save_yaml_store({})
        shutil.rmtree(store.parent / "packages" / "p")
        assert "echo" not in load_backends()
        with pytest.raises(ValueError):
            validate_backend_type("echo")

    def test_two_packages_with_one_name_take_nothing_else_away(self, store):
        for package in ("a", "b"):
            install_backend_package(store.parent, package, [echo_backend()])
        backends = load_backends()
        assert "echo" not in backends and "codex" in backends


class TestOldProfilesOfACatalogProvider:
    """What a user wrote for a provider before the catalog had one of that name."""

    @pytest.mark.parametrize(
        "written, address, variable",
        [
            (
                {"provider": "deepseek", "base_url": "https://team.example/v1"},
                *("https://team.example/v1", ""),
            ),
            (
                {
                    "provider": "deepseek",
                    "backend_type": "openai",
                    "base_url": "https://team.example/v1",
                    "api_key_env": "TEAM_DS",
                },
                *("https://team.example/v1", "TEAM_DS"),
            ),
            ({"provider": "deepseek", "api_key_env": "TEAM_DS"}, None, "TEAM_DS"),
            (
                {"provider": "deepseek", "base_url": "https://api.deepseek.com/v1"},
                *("https://api.deepseek.com/v1", "DEEPSEEK_API_KEY"),
            ),
        ],
    )
    def test_its_address_and_key_stay(self, written, address, variable):
        address = address or load_backends()["deepseek"].base_url
        save_yaml_store({"profiles": {"team": {"model": "ds", **written}}})
        for _ in range(2):  # as it was read, and as it was written again
            profile = get_profile("deepseek/team")
            assert (profile.base_url, profile.api_key_env) == (address, variable)
            set_default_model("deepseek/team")

    @pytest.mark.parametrize("section", ["profiles", "presets"])
    @pytest.mark.parametrize("owner", ["provider", "backend_type"])
    def test_an_address_of_the_provider_says_whose_it_is(self, section, owner):
        endpoint = "https://api.deepseek.com/v1"
        team = {"model": "ds", "base_url": endpoint, "api_key_env": "TEAM_DS"}
        save_yaml_store({section: {"team": {owner: "openai", **team}}})
        for _ in range(2):
            profile = get_profile("deepseek/team")
            assert (profile.base_url, profile.api_key_env) == (endpoint, "TEAM_DS")
            set_default_model("deepseek/team")


def test_a_worker_uses_the_address_of_its_host_unless_it_has_its_own():
    regional = "https://team.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
    try:
        set_remote_backend(LLMBackend("qwen", "openai", regional, "TEAM_QWEN"))
        assert load_backends()["qwen"].base_url == regional
        set_default_model("qwen/team")
        assert "qwen" not in load_yaml_store().get("backends", {})
        local = {"backend_type": "openai", "base_url": "http://localhost:9000/v1"}
        save_yaml_store({"backends": {"qwen": local}})
        assert load_backends()["qwen"].base_url == local["base_url"]
    finally:
        clear_remote_backends()
