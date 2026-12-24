"""Unit tests for credential-only providers in the Rich settings overlay."""

from kohakuterrarium.builtins.cli_rich.dialogs.settings import settings
from kohakuterrarium.builtins.cli_rich.dialogs.settings.settings import SettingsOverlay
from kohakuterrarium.llm.profiles.resolve import load_backends, save_backend
from kohakuterrarium.llm.profiles.types import LLMBackend


class TestSettingsCredentialProviders:
    def test_deepseek_key_is_visible_without_an_llm_backend(self, monkeypatch):
        monkeypatch.setattr(settings, "load_backends", lambda: {})
        monkeypatch.setattr(
            settings,
            "get_api_key",
            lambda provider: "ds-secret" if provider == "deepseek" else "",
        )

        rows = SettingsOverlay()._load_keys()
        deepseek = next(row for row in rows if row["provider"] == "deepseek")

        assert deepseek["has_key"] is True
        assert deepseek["env"] == "DEEPSEEK_API_KEY"
        assert "ds-secret" not in deepseek["masked"]


class TestSettingsProviderForm:
    def test_an_edit_keeps_what_the_form_does_not_show(self):
        kept = {"provider_name": "openai", "provider_native_tools": ["image_gen"]}
        save_backend(LLMBackend("relay", "openai", "https://old.example/v1", **kept))
        overlay = SettingsOverlay()
        row = next(r for r in overlay._load_providers() if r["name"] == "relay")
        form = overlay._form = overlay._build_provider_form(row)
        next(f for f in form.fields if f.key == "base_url").value = "https://new/v1"
        overlay._form_submit()
        saved = load_backends()["relay"]
        assert saved.base_url == "https://new/v1"
        assert {key: getattr(saved, key) for key in kept} == kept


class TestSettingsMcpHeaders:
    def test_editing_a_server_in_the_form_keeps_its_headers(self, monkeypatch):
        server = {
            "name": "remote",
            "transport": "streamable_http",
            "url": "http://h/mcp",
            "headers": {"Authorization": "Bearer t0ken"},
        }
        monkeypatch.setattr(settings, "load_servers", lambda: [server])

        overlay = SettingsOverlay()
        row = next(r for r in overlay._load_mcp() if r["name"] == "remote")
        form = overlay._build_mcp_form(row)

        assert next(f for f in form.fields if f.key == "headers").value == (
            '"Authorization: Bearer t0ken"'
        )


class TestSettingsMcpPaste:
    def test_what_a_readme_gives_fills_the_form(self):
        overlay = SettingsOverlay()
        overlay.open()
        overlay.tab = "MCP"
        pasted = '{"mcpServers": {"gh": {"command": "gh-mcp", "env": {"T": "<t>"}}}}'
        overlay.handle_text(pasted)
        form = overlay._form
        shown = {field.key: field.value for field in form.fields}
        assert (shown["name"], shown["command"], shown["env"]) == (
            "gh",
            "gh-mcp",
            "T=<t>",
        )
        assert "<t>" in form.message


class TestSettingsMcpTransport:
    def test_legacy_http_entry_shows_as_sse_and_streamable_is_offered(
        self, monkeypatch
    ):
        server = {"name": "old", "transport": "http", "url": "http://h/sse"}
        monkeypatch.setattr(settings, "load_servers", lambda: [server])

        overlay = SettingsOverlay()
        row = next(r for r in overlay._load_mcp() if r["name"] == "old")
        form = overlay._build_mcp_form(row)
        transport = next(f for f in form.fields if f.key == "transport")

        assert transport.options == ["stdio", "streamable_http", "sse"]
        assert transport.value == "sse"
        new_form = overlay._build_mcp_form(None)
        assert next(f for f in new_form.fields if f.key == "transport").value == (
            "stdio"
        )
