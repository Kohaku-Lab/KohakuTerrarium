"""What somebody is told who names a model that cannot be used."""

import json

import pytest

from kohakuterrarium.llm.presets.catalog import get_all_presets, successor_of
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.backends import save_yaml_store
from kohakuterrarium.llm.profiles.resolve import save_backend, save_profile
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from kohakuterrarium.llm.presets.usable import model_refusal, usable_models

NO_KEY = "has no key or sign-in, which only the user can add"
SPEED = {"speed": {"slow": {"service_tier": "flex"}, "fast": {"service_tier": "fast"}}}
RETIRED = next(
    f"openai/{name}"
    for provider, name in get_all_presets()
    if provider == "openai" and successor_of(provider, name)
)


@pytest.fixture
def usable():
    """``openai`` has a key, ``relay`` has none, ``home`` is a server that needs none."""
    save_api_key("openai", "a-secret")
    for name, url in (
        ("home", "http://127.0.0.1:9/v1"),
        ("relay", "https://relay.example/v1"),
    ):
        save_backend(LLMBackend(name, "openai", url))
        save_profile(LLMPreset("own/tiny", "t", name, variation_groups=SPEED))
        save_profile(LLMPreset("big", "b", name, context_aliases={"whole": 9000}))
    return usable_models()


# The selector, and what the answer says; without words it can be used.
@pytest.mark.parametrize(
    ("selector", "words"),
    [
        ("home/big", ""),
        ("home/big@context=200k", ""),
        ("home/big@whole", ""),
        ("home/own/tiny@fast", ""),
        ("openai/gpt-6-luna@reasoning=high", ""),
        (RETIRED, ""),
        ("demo/demo-en", ""),
        # Two providers have it, one of them can be used.
        ("big", "Closest: home/big."),
        ("home/bigg", "Closest: home/big."),
        ("nowhere/big", "Closest: home/big."),
        ("home/own/tiny@speed=warp", "home/own/tiny takes speed=slow|fast."),
        ("home/own/tiny@haste=fast", "home/own/tiny takes speed=slow|fast."),
        ("home/big@speed=fast", "home/big takes no options."),
        ("home/big@", "home/big takes no options."),
        ("relay/big", f"relay {NO_KEY}"),
        ("relay/big", "The same model: home/big."),
        ("relay/big@speed=fast", f"relay {NO_KEY}"),
        ("codex/gpt-6-luna", f"codex {NO_KEY}"),
        ("quite-another-thing", "is called 'quite-another-thing'."),
        ("@high", "is called ''."),
    ],
)
def test_what_is_said_of_a_name(usable, selector, words):
    said = model_refusal(selector, usable)
    assert words in said and bool(said) == bool(words)


def test_the_list_has_what_can_be_used_and_no_secret(usable):
    names = [one.selector for one in usable]
    assert {one.provider for one in usable} == {"openai", "home"}
    assert {"home/big", "home/own/tiny", RETIRED} <= set(names)
    assert not next(one for one in usable if one.selector == RETIRED).front
    told = json.dumps([one.to_dict() for one in usable])
    assert "a-secret" not in told and "127.0.0.1" not in told


def test_a_login_the_user_has_not_agreed_to_is_told_and_not_listed(
    tmp_path, monkeypatch
):
    save_yaml_store({})
    login_consent.ensure_recorded()
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    tokens = {"access_token": "t", "refresh_token": "r"}
    (tmp_path / "auth.json").write_text(json.dumps({"tokens": tokens}))
    assert usable_models() == []
    said = model_refusal("codex/gpt-6-luna", [])
    assert "a login that the user has not let KT use yet" in said


def test_a_sign_in_that_stays_here_is_not_offered_to_other_machines(monkeypatch):
    save_api_key("openai", "k")
    monkeypatch.setattr(
        "kohakuterrarium.llm.presets.usable.provider_available",
        lambda name: name in ("openai", "grok-subscription"),
    )
    monkeypatch.setattr(
        "kohakuterrarium.llm.profiles.resolve.GrokTokens.available", lambda: True
    )
    assert {one.provider for one in usable_models()} == {"openai", "grok-subscription"}
    assert {one.provider for one in usable_models(to_lend=True)} == {"openai"}
