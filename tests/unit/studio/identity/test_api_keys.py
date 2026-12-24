"""Unit tests for :mod:`kohakuterrarium.studio.identity.api_keys`."""

import pytest

from kohakuterrarium.studio.identity import api_keys as mod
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


class _FakeBackend:
    def __init__(self, backend_type="openai", api_key_env="OPENAI_KEY"):
        self.backend_type = backend_type
        self.api_key_env = api_key_env


@pytest.fixture(autouse=True)
def _mock_backend_layer(monkeypatch):
    """Replace the llm-layer functions so tests don't touch real files."""
    state = {
        "backends": {
            "openai": _FakeBackend(),
            "anthropic": _FakeBackend("anthropic", "AKEY"),
        },
        "stored_keys": {"openai": "sk-abc"},
        "masked": {"openai": "sk-...***"},
    }

    def load_backends():
        return state["backends"]

    def get_api_key(provider):
        return state["stored_keys"].get(provider, "")

    def save_api_key(provider, key):
        if key:
            state["stored_keys"][provider] = key
        else:
            state["stored_keys"].pop(provider, None)

    def list_api_keys():
        return state["masked"]

    def is_available(name):
        return name in state["stored_keys"]

    monkeypatch.setattr(mod, "load_backends", load_backends)
    monkeypatch.setattr(mod, "get_api_key", get_api_key)
    monkeypatch.setattr(mod, "backend_api_key", lambda name, env: get_api_key(name))
    monkeypatch.setattr(mod, "save_api_key", save_api_key)
    monkeypatch.setattr(mod, "list_api_keys", list_api_keys)
    monkeypatch.setattr(mod, "_is_available", is_available)
    return state


class TestPackageBackendCredentials:
    def test_own_login_package_backend_has_no_key_row(
        self, _mock_backend_layer, kt_home
    ):
        install_backend_package(
            kt_home,
            "p",
            [echo_backend("echo-own", credentials="external"), echo_backend()],
        )
        _mock_backend_layer["backends"]["echo-own"] = _FakeBackend("echo-own", "")
        _mock_backend_layer["backends"]["echo"] = _FakeBackend("echo", "")
        providers = {row["provider"] for row in list_keys_payload()}
        assert "echo" in providers
        assert "echo-own" not in providers
        with pytest.raises(LookupError):
            set_key("echo-own", "k")


# ── list_keys_payload ────────────────────────────────────────────


class TestListKeysPayload:

    def test_includes_credential_only_provider(self):
        out = list_keys_payload()

        deepseek = next(e for e in out if e["provider"] == "deepseek")
        assert deepseek["backend_type"] == "credential"
        assert deepseek["env_var"] == "DEEPSEEK_API_KEY"
        assert deepseek["has_key"] is False
        assert deepseek["available"] is False


# ── list_keys_for_cli ────────────────────────────────────────────


class TestListKeysForCli:

    def test_env_source(self, monkeypatch):
        monkeypatch.setenv("AKEY", "from-env")
        rows = list_keys_for_cli()
        anth_row = next(r for r in rows if r["provider"] == "anthropic")
        assert anth_row["source"] == "env"
        assert "(from env)" in anth_row["shown"]
