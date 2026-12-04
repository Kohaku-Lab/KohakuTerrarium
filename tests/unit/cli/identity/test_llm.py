"""Tests for the interactive LLM preset editor."""

from kohakuterrarium.cli.identity.llm import add_or_update_cli
from kohakuterrarium.llm.profiles.resolve import LLMPreset, load_presets, save_profile


def test_unrelated_cli_edit_preserves_preset_dialect(monkeypatch):
    save_profile(
        LLMPreset(
            name="tuned", model="original", provider="openai", api_dialect="gemini"
        )
    )
    monkeypatch.setattr(
        "builtins.input",
        lambda prompt="": "updated" if prompt.startswith("API model name") else "",
    )

    assert add_or_update_cli("openai/tuned") == 0

    saved = load_presets()[("openai", "tuned")]
    assert saved.model == "updated"
    assert saved.api_dialect == "gemini"
