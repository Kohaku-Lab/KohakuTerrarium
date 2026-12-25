"""``kt config mcp list`` and ``kt mcp logout``."""

import pytest

from kohakuterrarium.cli import main
from kohakuterrarium.errors import MCPConfigError
from kohakuterrarium.mcp import oauth
from kohakuterrarium.studio.identity.mcp.servers import save_servers

SECRET = "Bearer s3cret-token"
REMOTE = {
    "name": "remote",
    "transport": "streamable_http",
    "url": "https://mcp.example/mcp",
    "headers": {"Authorization": SECRET},
}


@pytest.fixture
def kt(monkeypatch, capsys):
    def run(*words) -> tuple[int, str]:
        monkeypatch.setattr("sys.argv", ["kt", *words])
        code, said = main(), capsys.readouterr().out
        assert SECRET not in said
        return code, said

    return run


@pytest.fixture
def agent(tmp_path):
    """A creature that has its server from the one it builds on."""
    for name, text in (
        (
            "base",
            "mcp_servers:\n  - name: remote\n    transport: streamable_http\n"
            f"    url: https://own.example\n    headers: {{Authorization: '{SECRET}'}}",
        ),
        ("child", "base_config: ../base"),
    ):
        (tmp_path / name).mkdir()
        (tmp_path / name / "config.yaml").write_text(f"name: {name}\n{text}\n")
    return str(tmp_path / "child")


def test_a_list_names_the_headers_and_never_their_values(kt, agent):
    save_servers([REMOTE])
    assert "Authorization" in kt("config", "mcp", "list")[1]
    base = agent.replace("child", "base")
    assert "Authorization" in kt("mcp", "list", "--agent", base)[1]


def test_logout_forgets_the_login_of_the_server_that_is_meant(kt, agent, monkeypatch):
    left = []
    monkeypatch.setattr(oauth, "logout", lambda server: left.append(server.url))
    save_servers([REMOTE])
    assert kt("mcp", "logout", "remote")[0] == 0
    assert kt("mcp", "logout", "remote", "--agent", agent)[0] == 0
    assert left == ["https://mcp.example/mcp", "https://own.example"]
    code, said = kt("mcp", "logout", "ghost")
    assert code == 1 and "no MCP server ghost" in said and len(left) == 2


def test_a_logout_that_failed_is_not_told_as_done(kt, monkeypatch):
    def fail(_server):
        raise MCPConfigError(f"no keyring for {SECRET}")

    monkeypatch.setattr(oauth, "logout", fail)
    save_servers([REMOTE])
    code, said = kt("mcp", "logout", "remote")
    assert code == 1 and "could not be removed" in said and SECRET not in said
