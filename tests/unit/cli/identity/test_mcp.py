"""Unit tests for :mod:`kohakuterrarium.cli.identity.mcp`."""

from kohakuterrarium.cli.identity.mcp import (
    list_cli,
    list_for_agent_cli,
    logout_cli,
)
from kohakuterrarium.errors import MCPConfigError
from kohakuterrarium.mcp import oauth
from kohakuterrarium.studio.identity.mcp.servers import save_servers

SECRET = "Bearer s3cret-token"


def _capture_logout(monkeypatch, error=None):
    calls = []

    def fake_logout(config):
        calls.append(config)
        if error is not None:
            raise error

    monkeypatch.setattr(oauth, "logout", fake_logout)
    return calls


class TestListing:
    def test_global_listing_names_headers_without_their_values(
        self, tmp_path, monkeypatch, capsys
    ):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        save_servers(
            [
                {
                    "name": "remote",
                    "transport": "streamable_http",
                    "url": "http://h/mcp",
                    "headers": {"Authorization": SECRET},
                }
            ]
        )
        assert list_cli() == 0
        out = capsys.readouterr().out
        assert "headers:   ['Authorization']" in out
        assert SECRET not in out

    def test_agent_listing_names_headers_without_their_values(self, tmp_path, capsys):
        (tmp_path / "config.yaml").write_text(
            "name: a\n"
            "mcp_servers:\n"
            "  - name: remote\n"
            "    transport: streamable_http\n"
            "    url: http://h/mcp\n"
            f"    headers: {{Authorization: '{SECRET}'}}\n",
            encoding="utf-8",
        )
        assert list_for_agent_cli(str(tmp_path)) == 0
        out = capsys.readouterr().out
        assert "Headers: Authorization" in out
        assert SECRET not in out


class TestLogout:
    def test_global_entry_builds_config_and_calls_oauth(
        self, tmp_path, monkeypatch, capsys
    ):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        save_servers(
            [
                {
                    "name": "remote",
                    "transport": "streamable_http",
                    "url": "https://mcp.example/mcp",
                    "headers": {"Authorization": SECRET},
                }
            ]
        )
        calls = _capture_logout(monkeypatch)

        assert logout_cli("remote") == 0

        assert len(calls) == 1
        assert calls[0].name == "remote"
        assert calls[0].transport == "streamable_http"
        assert calls[0].url == "https://mcp.example/mcp"
        out = capsys.readouterr().out
        assert "credentials cleared" in out
        assert SECRET not in out

    def test_agent_uses_effective_config_with_inheritance(
        self, tmp_path, monkeypatch, capsys
    ):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
        base = tmp_path / "base"
        child = tmp_path / "child"
        base.mkdir()
        child.mkdir()
        (base / "config.yaml").write_text(
            "name: base\n"
            "mcp_servers:\n"
            "  - name: remote\n"
            "    transport: streamable_http\n"
            "    url: https://mcp.example/inherited\n",
            encoding="utf-8",
        )
        (child / "config.yaml").write_text(
            "name: child\nbase_config: ../base\n", encoding="utf-8"
        )
        calls = _capture_logout(monkeypatch)

        assert logout_cli("remote", str(child)) == 0

        assert len(calls) == 1
        assert calls[0].name == "remote"
        assert calls[0].url == "https://mcp.example/inherited"
        assert "credentials cleared" in capsys.readouterr().out

    def test_missing_server_fails_without_calling_oauth(
        self, tmp_path, monkeypatch, capsys
    ):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        calls = _capture_logout(monkeypatch)

        assert logout_cli("missing") == 1

        assert calls == []
        out = capsys.readouterr().out
        assert "MCP server not found." in out
        assert "missing" not in out

    def test_oauth_error_returns_failure(self, tmp_path, monkeypatch, capsys):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        save_servers(
            [
                {
                    "name": "remote",
                    "transport": "streamable_http",
                    "url": "https://mcp.example/mcp",
                }
            ]
        )
        calls = _capture_logout(
            monkeypatch, error=MCPConfigError("MCP logout requires keyring")
        )

        assert logout_cli("remote") == 1

        assert len(calls) == 1
        out = capsys.readouterr().out
        assert "MCP logout failed" in out
        assert "MCP logout requires keyring" not in out
        assert "credentials cleared" not in out
