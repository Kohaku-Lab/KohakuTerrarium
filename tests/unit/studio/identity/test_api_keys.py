"""Which providers are asked for a key, and where the one in use comes from."""

import pytest

from kohakuterrarium.llm.profiles.api_keys import list_api_keys
from kohakuterrarium.llm.profiles.resolve import get_default_model, save_backend
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.studio.identity.api_keys import (
    add_key,
    change_keys,
    key_provider_names,
    list_keys_for_cli,
    list_keys_payload,
    set_key,
)
from kohakuterrarium.studio.identity.own_sign_in import NoKeyTakenError
from tests.unit._fakes.package_backend import (
    echo_backend,
    install_backend_package,
    kt_home,  # noqa: F401
)


def test_a_program_with_a_login_of_its_own_is_not_asked_for_a_key(kt_home):
    own = echo_backend("echo-own", credentials="external")
    install_backend_package(kt_home, "p", [own, echo_backend()])
    providers = {row["provider"] for row in list_keys_payload()}
    assert "echo" in providers and "echo-own" not in providers
    # Codex behind an address of one's own takes a key.
    save_backend(LLMBackend("mine", "codex", "http://127.0.0.1:9/v1"))
    names = key_provider_names()
    assert {"echo", "mine"} <= {*names}
    set_key("mine", "sk-mine")
    before = list_api_keys()
    for name, way in {
        "echo-own": "through its package p",
        "codex": "kt login codex",
        "grok-subscription": "grok login",
    }.items():
        assert name not in names
        for keep in (
            lambda name=name: set_key(name, "k"),
            lambda name=name: add_key(name, "k", "Work"),
            lambda name=name: change_keys(name, key_id="x", key="k"),
        ):
            with pytest.raises(NoKeyTakenError, match=way):
                keep()
    assert list_api_keys() == before


def test_a_key_of_the_environment_is_told_and_not_shown(kt_home, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-canary")
    set_key("openai", "sk-key-one-2345")
    rows = {row["provider"]: row for row in list_keys_for_cli()}
    assert [rows[one]["source"] for one in ("anthropic", "openai", "deepseek")] == [
        "env",
        "stored",
        "missing",
    ]
    assert "canary" not in str(rows) and "key-one" not in str(rows)


def test_a_second_key_leaves_the_model_one_works_with(kt_home):
    set_key("deepseek", "sk-key-one-2345")
    begun = get_default_model()
    set_key("openai", "sk-key-two-2345")
    assert begun.startswith("deepseek/") and get_default_model() == begun
