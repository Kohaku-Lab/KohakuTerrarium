"""The settings of the inline terminal: providers, keys, the default model, MCP servers."""

import pytest

from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.resolve import (
    get_default_model,
    load_backends,
    load_presets,
    save_backend,
    save_profile,
    set_default_model,
)
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from kohakuterrarium.studio.identity.mcp.servers import load_servers, save_servers
from kohakuterrarium.terminal.rich.dialogs.settings.settings import SettingsOverlay


def _open(tab, **row):
    """The overlay on a tab, with the cursor on the row that has these values."""
    overlay = SettingsOverlay()
    overlay.open()
    overlay.tab = tab
    if row:
        rows = overlay._entries[tab]
        (at,) = (n for n, one in enumerate(rows) if row.items() <= one.items())
        overlay._cursor[tab] = at
    return overlay


def _fill(overlay, **values):
    """Change these fields of the open form and save it."""
    for field in overlay._form.fields:
        field.value = values.get(field.key, field.value)
    overlay._form_submit()


@pytest.mark.parametrize(
    "transport, dialect, tools",
    [
        ("openai", "gemini", ["image_gen"]),
        ("anthropic", None, []),
        ("codex", None, []),
    ],
)
def test_an_edited_provider_keeps_what_the_form_does_not_show(
    transport, dialect, tools
):
    """What was set for one transport does not go along to another."""
    old = {"base_url": "https://old/v1", "api_dialect": "gemini"}
    save_backend(
        LLMBackend("relay", "openai", **old, provider_native_tools=["image_gen"])
    )
    overlay = _open("Providers", name="relay")
    overlay._list_activate()
    _fill(overlay, base_url="https://new/v1", backend_type=transport)
    saved = load_backends()["relay"]
    assert (saved.base_url, saved.backend_type) == ("https://new/v1", transport)
    assert (saved.api_dialect, saved.provider_native_tools) == (dialect, tools)


@pytest.mark.parametrize("key, kept", [("y", True), ("p", False)])
def test_a_deleted_provider_leaves_or_takes_its_models(key, kept):
    save_backend(LLMBackend("relay", "openai"))
    save_profile(LLMPreset("fast", "m1", "relay"))
    set_default_model("relay/fast")
    overlay = _open("Providers", name="relay")
    overlay._list_delete()
    assert "Its models: fast" in overlay._confirm.message
    assert "p Yes, and its models too" in overlay.render(120)
    overlay.handle_text(key)
    assert "relay" not in load_backends()
    assert (("relay", "fast") in load_presets()) is kept
    assert (get_default_model() == "relay/fast") is kept
    waiting = [row for row in overlay._entries["Models"] if row["provider"] == "relay"]
    assert [row["provider_missing"] for row in waiting] == ([True] if kept else [])


def test_a_provider_without_models_offers_no_second_yes():
    save_backend(LLMBackend("relay", "openai"))
    overlay = _open("Providers", name="relay")
    overlay._list_delete()
    assert "its models too" not in overlay.render(120)
    overlay.handle_text("p")
    assert "relay" in load_backends()
    overlay.handle_text("y")
    assert "relay" not in load_backends()


def test_a_model_of_two_providers_becomes_the_default_of_the_chosen_one():
    chosen = {"name": "claude-opus-4.8", "provider": "anthropic"}
    overlay = _open("Models", **chosen)
    overlay._list_activate()
    assert "no key yet" in overlay._flash and not get_default_model()

    save_api_key("anthropic", "sk-test")
    save_api_key("openrouter", "sk-test")
    overlay = _open("Models", **chosen)
    overlay._list_activate()
    assert get_default_model() == "anthropic/claude-opus-4.8"
    default = [row for row in overlay._entries["Models"] if row["is_default"]]
    assert [{key: row[key] for key in chosen} for row in default] == [chosen]


def test_a_key_for_a_tool_alone_is_listed_and_never_shown():
    save_api_key("deepseek", "ds-very-secret")
    rows = {row["provider"]: row for row in _open("API keys")._entries["API keys"]}
    assert rows["deepseek"]["has_key"] is True
    assert rows["deepseek"]["env"] == "DEEPSEEK_API_KEY"
    assert "ds-very-secret" not in rows["deepseek"]["masked"]


def test_an_edited_mcp_server_keeps_its_headers_and_an_old_one_its_transport():
    remote = {
        "name": "remote",
        "transport": "streamable_http",
        "url": "http://h/mcp",
        "headers": {"Authorization": "Bearer t0ken"},
    }
    save_servers([remote, {"name": "old", "transport": "http", "url": "http://h/sse"}])
    overlay = _open("MCP", name="remote")
    overlay._list_activate()
    _fill(overlay, url="http://new/mcp")
    saved = {server["name"]: server for server in load_servers()}["remote"]
    assert (saved["url"], saved["headers"]) == ("http://new/mcp", remote["headers"])

    overlay = _open("MCP", name="old")
    overlay._list_activate()
    (transport,) = (f for f in overlay._form.fields if f.key == "transport")
    assert transport.options == ["stdio", "streamable_http", "sse"]
    assert transport.value == "sse"


def test_what_a_readme_says_of_a_server_fills_the_form_when_it_is_pasted():
    overlay = _open("MCP")
    overlay.handle_text(
        '{"mcpServers": {"gh": {"command": "gh-mcp", "env": {"T": "<t>"}}}}'
    )
    shown = {field.key: field.value for field in overlay._form.fields}
    assert (shown["name"], shown["command"], shown["env"]) == ("gh", "gh-mcp", "T=<t>")
    assert "<t>" in overlay._form.message
