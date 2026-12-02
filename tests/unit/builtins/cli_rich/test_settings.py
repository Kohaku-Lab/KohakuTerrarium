"""Tests for the Rich CLI settings overlay."""

from kohakuterrarium.builtins.cli_rich.dialogs.settings.settings import SettingsOverlay
from kohakuterrarium.llm.profiles.resolve import LLMBackend, load_backends, save_backend


def test_provider_form_edit_preserves_dialect():
    save_backend(LLMBackend(name="relay", backend_type="openai", api_dialect="gemini"))
    overlay = SettingsOverlay()
    row = next(row for row in overlay._load_providers() if row["name"] == "relay")
    form = overlay._build_provider_form(row)
    next(field for field in form.fields if field.key == "base_url").value = (
        "https://relay.example/v1"
    )
    overlay._form = form
    overlay._form_submit()

    saved = load_backends()["relay"]
    assert saved.base_url == "https://relay.example/v1"
    assert saved.api_dialect == "gemini"
