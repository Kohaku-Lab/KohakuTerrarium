"""Which providers are asked for a key, and where the one in use comes from."""

import pytest

from kohakuterrarium.llm.profiles.resolve import get_default_model
from kohakuterrarium.studio.identity.api_keys import (
    list_keys_for_cli,
    list_keys_payload,
    set_key,
)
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
    with pytest.raises(LookupError):
        set_key("echo-own", "k")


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
