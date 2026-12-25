"""Tests for the Rich CLI settings overlay."""

import pytest

from kohakuterrarium.builtins.cli_rich.dialogs.settings.settings import SettingsOverlay
from kohakuterrarium.llm.profiles.resolve import (
    LLMBackend,
    LLMPreset,
    get_default_model,
    load_backends,
    load_presets,
    save_backend,
    save_profile,
    set_default_model,
)


@pytest.mark.parametrize("transport", ["openai", "anthropic", "codex"])
def test_provider_form_edit_preserves_compatible_dialect(transport):
    save_backend(LLMBackend(name="relay", backend_type="openai", api_dialect="gemini"))
    overlay = SettingsOverlay()
    row = next(row for row in overlay._load_providers() if row["name"] == "relay")
    form = overlay._build_provider_form(row)
    next(field for field in form.fields if field.key == "base_url").value = (
        "https://relay.example/v1"
    )
    next(field for field in form.fields if field.key == "backend_type").value = (
        transport
    )
    overlay._form = form
    overlay._form_submit()

    saved = load_backends()["relay"]
    assert saved.base_url == "https://relay.example/v1"
    assert saved.backend_type == transport
    assert saved.api_dialect == ("gemini" if transport == "openai" else None)


def _asked_to_delete(name):
    overlay = SettingsOverlay()
    overlay.open()
    overlay.tab = "Providers"
    rows = overlay._entries["Providers"]
    overlay._cursor["Providers"] = [row["name"] for row in rows].index(name)
    overlay._list_delete()
    return overlay


@pytest.mark.parametrize("key, kept", [("y", True), ("p", False)])
def test_deleting_a_provider_names_its_presets_and_can_take_them(key, kept):
    save_backend(LLMBackend("relay", "openai"))
    save_profile(LLMPreset("fast", "m1", "relay"))
    set_default_model("relay/fast")
    overlay = _asked_to_delete("relay")
    assert "Its models: fast" in overlay._confirm.message
    assert "p Yes, and its models too" in overlay.render(120)
    overlay.handle_text(key)
    assert "relay" not in load_backends()
    assert (("relay", "fast") in load_presets()) is kept
    assert (get_default_model() == "relay/fast") is kept
    assert "The default model" in overlay._flash
    waiting = [row for row in overlay._entries["Models"] if row["provider"] == "relay"]
    assert [row["provider_missing"] for row in waiting] == ([True] if kept else [])


def test_a_provider_without_presets_offers_no_second_yes():
    save_backend(LLMBackend("relay", "openai"))
    overlay = _asked_to_delete("relay")
    assert "its models too" not in overlay.render(120)
    overlay.handle_text("p")
    assert "relay" in load_backends()
    overlay.handle_text("y")
    assert "relay" not in load_backends()
