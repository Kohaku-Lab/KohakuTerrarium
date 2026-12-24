"""Where a key is looked for, in which order, and what of it is shown."""

import pytest

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.llm.profiles.api_keys import (
    PROVIDER_KEY_MAP,
    backend_api_key,
    clear_api_key_resolver,
    get_api_key,
    has_api_key,
    list_api_keys,
    register_api_key_resolver,
    save_api_key,
)


@pytest.fixture(autouse=True)
def keys_file(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    for name in PROVIDER_KEY_MAP.values():
        monkeypatch.delenv(name, raising=False)
    clear_api_key_resolver()
    yield tmp_path / "api_keys.yaml"
    clear_api_key_resolver()


@pytest.mark.parametrize("text", [None, "this: is: not: [", "- just\n- a list\n"])
def test_a_file_without_keys(keys_file, text):
    if text:
        keys_file.write_text(text, encoding="utf-8")
    assert get_api_key("openai") == "" and not has_api_key("openai")
    assert list_api_keys() == {}


@pytest.mark.parametrize("text", ["openai: sk: bad", "- openai"])
@pytest.mark.parametrize("change", [("anthropic", "new"), ("openai", "")])
def test_a_file_that_cannot_be_read_is_not_written_over(keys_file, text, change):
    keys_file.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match="api_keys.yaml"):
        save_api_key(*change)
    assert keys_file.read_text(encoding="utf-8") == text


@pytest.mark.parametrize(
    "saved, environment, asked, found",
    [
        ({"openai": "old"}, {"OPENAI_API_KEY": "env"}, "openai", "old"),
        ({"openai": ""}, {"OPENAI_API_KEY": "env"}, "openai", "env"),
        ({"anthropic": "other"}, {}, "openai", ""),
        ({"deepseek": "k"}, {}, "DEEPSEEK_API_KEY", "k"),
        ({}, {"MYCUSTOM": "k"}, "MYCUSTOM", "k"),
    ],
)
def test_the_file_goes_before_the_environment(
    monkeypatch, saved, environment, asked, found
):
    for provider, key in saved.items():
        save_api_key(provider, "replaced")
        save_api_key(provider, key)
    for name, key in environment.items():
        monkeypatch.setenv(name, key)
    assert get_api_key(asked) == found
    assert has_api_key(asked) is bool(found)


def test_a_provider_that_names_a_variable_for_its_key(monkeypatch):
    def found():
        return backend_api_key("glm", "SHARED_KEY")

    monkeypatch.delenv("SHARED_KEY", raising=False)
    assert found() == ""
    monkeypatch.setenv("SHARED_KEY", "environment")
    assert found() == "environment"
    save_api_key("SHARED_KEY", "file")
    assert found() == "file"
    assert backend_api_key("glm", "") == ""
    save_api_key("glm", "own")
    assert found() == "own"


def test_who_answers_for_the_keys_answers_alone(monkeypatch):
    """A host decides for its accounts: what it does not give is not looked for."""
    save_api_key("openai", "file")
    monkeypatch.setenv("OPENAI_API_KEY", "environment")
    asked = []

    def answers(provider):
        asked.append(provider)
        if provider == "gemini":
            raise RuntimeError("broken")
        return "given" if provider == "deepseek" else ""

    register_api_key_resolver(answers)
    assert get_api_key("DEEPSEEK_API_KEY") == "given" and has_api_key("deepseek")
    assert get_api_key("openai") == get_api_key("gemini") == ""
    assert asked[0] == "deepseek"
    clear_api_key_resolver()
    assert get_api_key("openai") == "file"


def test_a_list_shows_the_ends_of_long_keys_only():
    keys = {"openai": "sk-openai-longkey", "gemini": "12345678", "mimo": ""}
    for provider, key in keys.items():
        save_api_key(provider, key)
    assert list_api_keys() == {"openai": "sk-o...gkey", "gemini": "****"}
