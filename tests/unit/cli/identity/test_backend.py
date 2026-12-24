"""Tests for deleting a provider with ``kt config provider delete``."""

import argparse
import sys

import pytest

from kohakuterrarium.cli.config.config import config_cli
from kohakuterrarium.cli.identity.backend import delete_cli
from kohakuterrarium.cli.identity.llm import list_cli
from kohakuterrarium.cli.parser.config import add_config_subparser
from kohakuterrarium.llm.presets.store import load_presets
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.backends import load_backends
from kohakuterrarium.llm.profiles.resolve import save_backend, save_profile
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset


def delete(*options):
    parser = argparse.ArgumentParser()
    add_config_subparser(parser.add_subparsers())
    words = ["config", "provider", "delete", "acme", *options]
    return config_cli(parser.parse_args(words))


@pytest.fixture(autouse=True)
def acme():
    save_backend(LLMBackend("acme", "openai"))
    save_profile(LLMPreset("fast", "m1", "acme"))


@pytest.mark.parametrize(
    "options, terminal, answer, kept",
    [
        ((), False, None, True),
        (("--presets",), False, None, False),
        (("--presets",), True, None, False),
        (("--no-presets",), True, None, True),
        ((), True, "", True),
        ((), True, "y", False),
    ],
)
def test_its_presets_go_only_when_wanted(
    monkeypatch, capsys, options, terminal, answer, kept
):
    def ask(prompt=""):
        assert answer is not None, prompt
        return answer

    monkeypatch.setattr("builtins.input", ask)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: terminal, raising=False)
    assert delete(*options) == 0
    assert "acme" not in load_backends()
    assert (("acme", "fast") in load_presets()) is kept
    out = capsys.readouterr().out
    assert ("Presets without a provider now: acme/fast" in out) is kept
    assert ("Deleted presets: acme/fast" in out) is not kept
    list_cli()
    assert ("its provider is gone" in capsys.readouterr().out) is kept


def test_the_models_of_a_provider_are_listed_once_it_has_its_key(capsys):
    list_cli()
    before = capsys.readouterr().out
    assert "acme/fast" in before and "anthropic/" not in before
    save_api_key("anthropic", "sk-test")
    list_cli()
    assert "✓ anthropic/claude-opus" in capsys.readouterr().out
    list_cli(include_builtins=True)
    assert "· openai/" in capsys.readouterr().out


def test_a_built_in_provider_is_refused_without_a_question(monkeypatch, capsys):
    save_profile(LLMPreset("mine", "m", "openai"))
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    assert delete_cli("openai") == 1
    assert "Cannot delete built-in provider" in capsys.readouterr().out
    assert ("openai", "mine") in load_presets()


def test_an_unknown_provider_is_told(capsys):
    delete()
    assert delete() == 1
    assert "Provider not found: acme" in capsys.readouterr().out
