"""What the READMEs of MCP servers give to paste, read as entries of KT."""

import pytest

from kohakuterrarium.core.config.mcp_shapes import line_of, words_of
from kohakuterrarium.errors import MCPConfigError
from kohakuterrarium.mcp.entry.pasted import read_pasted

README = """Add this to your config:
```json
{
  "mcpServers": {
    // the server
    "github": {"type": "http", "url": "https://api.example.com/mcp/",
               "headers": {"Authorization": "Bearer YOUR_PAT"},},
  }
}
```
and restart Claude."""
VS_CODE = """{"mcp": {"inputs": [{"id": "tok"}], "servers": {"gh": {"command": "docker",
"args": ["run", "-i"], "env": {"TOK": "${input:tok}", "HOME": "${env:HOME}"}}}}}"""
CODEX = (
    '[mcp_servers.ctx]\ncommand = "npx"\nargs = ["ctx-mcp"]\nstartup_timeout_sec = 40'
)
CLAUDE = "claude mcp add notes -e KEY=abc -- npx -y notes-mcp --port 3"
CLAUDE_HTTP = 'claude mcp add --transport http pay https://pay.example/mcp -H "A: b c"'


def _server(name, command="", args=(), **more):
    kind = "stdio" if command else "streamable_http"
    program = {"command": command} if command else {}
    rest = {"args": list(args), "env": {}, "headers": {}}
    return {"name": name, "transport": kind, **program, **rest, **more}


@pytest.mark.parametrize(
    "text, server, blanks",
    [
        (
            README,
            _server(
                "github",
                url="https://api.example.com/mcp/",
                headers={"Authorization": "Bearer YOUR_PAT"},
            ),
            ["Authorization"],
        ),
        (
            '"files": {"command": "npx", "args": ["files-mcp", "/path/to/files"]}',
            _server("files", "npx", ["files-mcp", "/path/to/files"]),
            ["1"],
        ),
        (
            VS_CODE,
            _server(
                "gh",
                "docker",
                ["run", "-i"],
                env={"TOK": "${input:tok}", "HOME": "${HOME}"},
            ),
            ["TOK"],
        ),
        (CODEX, _server("ctx", "npx", ["ctx-mcp"], connect_timeout=40), []),
        (
            CLAUDE,
            _server(
                "notes", "npx", ["-y", "notes-mcp", "--port", "3"], env={"KEY": "abc"}
            ),
            [],
        ),
        (
            CLAUDE_HTTP,
            _server("pay", url="https://pay.example/mcp", headers={"A": "b c"}),
            [],
        ),
        (
            "$ npx -y @modelcontextprotocol/server-memory@latest",
            _server(
                "memory", "npx", ["-y", "@modelcontextprotocol/server-memory@latest"]
            ),
            [],
        ),
        (
            "TOKEN=abc uvx mcp-server-git \\\n  --repository C:\\my\\repo",
            _server(
                "git",
                "uvx",
                ["mcp-server-git", "--repository", "C:\\my\\repo"],
                env={"TOKEN": "abc"},
            ),
            [],
        ),
        (
            "https://mcp.example.com/mcp",
            _server("example", url="https://mcp.example.com/mcp"),
            [],
        ),
    ],
    ids="readme part vscode codex claude claude-http npx uvx address".split(),
)
def test_what_a_readme_gives(text, server, blanks):
    read = read_pasted(text)
    assert read.servers == [server]
    assert [one.key for one in read.blanks] == blanks


@pytest.mark.parametrize(
    "text, said",
    [
        ("", "No MCP server"),
        ('{"theme": "dark"}', "No MCP server"),
        ('{"mcpServers": {"a": {"command": "x" "args": []}}}', "line 1, column 38"),
        ('{"mcpServers": {"a": {"command": "x",', "line 1, column 38"),
    ],
)
def test_a_text_without_a_server_says_so(text, said):
    with pytest.raises(MCPConfigError, match=said):
        read_pasted(text)


@pytest.mark.parametrize(
    "words",
    [
        ["-y", "C:\\my files\\a", ""],
        ['{"a": "b"}', "it's", "both ' and \""],
    ],
)
def test_words_of_a_line_survive_a_form(words):
    assert words_of(line_of(words)) == words
