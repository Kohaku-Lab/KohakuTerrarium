"""CLI MCP management — global registry CRUD, per-agent listing and logout.

Delegates global and per-agent MCP operations to the canonical parser
:mod:`kohakuterrarium.studio.identity.mcp.servers`.
"""

import argparse
import asyncio
import re

from kohakuterrarium import mcp
from kohakuterrarium.cli.commands import build_parser
from kohakuterrarium.cli.config.prompts import prompt as _prompt
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.config.mcp_shapes import line_of
from kohakuterrarium.errors import MCPConfigError
from kohakuterrarium.mcp.client import MCPServerConfig
from kohakuterrarium.mcp.entry.pasted import PROGRAMS as _PROGRAMS
from kohakuterrarium.studio.identity.mcp.form import offered, save_all
from kohakuterrarium.studio.identity.mcp.managed import try_server
from kohakuterrarium.studio.identity.mcp.servers import (
    delete_server,
    find_server,
    load_agent_mcp_servers,
    load_servers,
    mcp_config_path,
    prompt_server_dict,
    upsert_server,
)

_FROM_WHEN = "Running creatures follow with their next message."
_PASTE = (
    "Paste the JSON, the command or the address that the README of the server gives,\n"
    "then an empty line. Only Enter: answer questions about each field instead."
)
_NAME = re.compile(r"[\w.@-]+")


def logout_cli(name: str, agent_path: str | None = None) -> int:
    """Clear local OAuth credentials for a configured MCP server."""
    try:
        if agent_path:
            servers = load_agent_config(agent_path).mcp_servers
            entry = next(
                (
                    server
                    for server in servers
                    if isinstance(server, dict) and server.get("name") == name
                ),
                None,
            )
        else:
            entry = find_server(name)
        if entry is None:
            print("MCP server not found.")
            return 1
        mcp.oauth.logout(MCPServerConfig.from_entry(entry))
    except Exception:
        print("MCP logout failed. Check the server configuration and OS keyring.")
        return 1
    print("Local MCP credentials cleared. Restart active sessions to disconnect.")
    return 0


def list_cli() -> int:
    """Show the global ``mcp_servers.yaml`` registry."""
    servers = load_servers()
    print(f"MCP config file: {mcp_config_path()}")
    if not servers:
        print("No MCP servers configured.")
        return 0
    print()
    for server in servers:
        print(f"- {server.get('name', '')}")
        print(f"  transport: {server.get('transport', 'stdio')}")
        if server.get("command"):
            print(f"  command:   {server.get('command', '')}")
        if server.get("args"):
            print(f"  args:      {server.get('args', [])}")
        if server.get("url"):
            print(f"  url:       {server.get('url', '')}")
        if server.get("connect_timeout") not in (None, ""):
            print(f"  timeout:   {server.get('connect_timeout')}s")
        if server.get("env"):
            print(f"  env keys:  {list((server.get('env') or {}).keys())}")
        if server.get("headers"):
            print(f"  headers:   {list((server.get('headers') or {}).keys())}")
    return 0


def add_cli(words: list[str]) -> int:
    """Add what ``words`` or a pasted text describe, or ask for each field.

    ``words`` are a name with a command or an address behind it, or one of these alone.
    """
    words = [word for at, word in enumerate(words) if word != "--" or at > 1]
    name = words[0] if words and _NAME.fullmatch(words[0]) else ""
    if not words:
        text = _pasted_text()
    elif len(words) == 1:
        text = "" if name else words[0]
    elif name and name not in _PROGRAMS:
        return _add_servers(line_of(words[1:]), name)
    else:
        text = line_of(words)
    if text.strip():
        return _add_servers(text)
    return add_or_update_cli(name or None)


def _pasted_text() -> str:
    """The lines up to an empty one, or one line that holds no JSON or TOML.

    An empty line inside a mapping belongs to it; two of them end that too.
    """
    print(_PASTE)
    lines: list[str] = []
    while True:
        try:
            line = input("> " if not lines else "")
        except EOFError:
            break
        lines.append(line)
        text = "".join(lines)
        if not re.search(r"[{\[]|\\$", text):
            break
        inside = text.count("{") > text.count("}")
        if not line.strip() and (not inside or not lines[-2].strip()):
            break
    return "\n".join(lines).strip()


def _add_servers(text: str, name: str = "") -> int:
    try:
        offer = offered(text)
    except MCPConfigError as e:
        print(str(e))
        return 1
    left = {}
    if offer.blanks:
        print("The README leaves these to you. Enter keeps what it says.")
        for at, blank in enumerate(offer.blanks):
            where = " ".join(filter(None, (blank.server, blank.field, blank.key)))
            left[at] = _prompt(where, blank.value)
    servers = offer.filled([left[at] for at in range(len(offer.blanks))])
    if name and len(servers) == 1:
        servers[0]["name"] = name
    try:
        save_all(servers)
    except ValueError as e:
        print(str(e))
        return 1
    for server in servers:
        print(f"Saved MCP server: {server['name']}")
        print(f"Try it: kt config mcp test {server['name']}")
    print(_FROM_WHEN)
    return 0


def test_cli(name: str) -> int:
    """Start a server once and show its tools, or why it does not work."""
    print(f"Starting {name}. A first start may download it.", flush=True)
    try:
        result = asyncio.run(try_server(name))
    except LookupError as e:
        print(str(e))
        return 1
    if not result["ok"]:
        print(result["error"])
        return 1
    print(f"{name} works, {result['tool_count']} tools:")
    for tool in result["tools"]:
        print(f"  {tool}")
    return 0


def add_or_update_cli(name: str | None) -> int:
    """Interactively add or update a global MCP server."""
    existing = find_server(name) if name else None
    try:
        server = prompt_server_dict(existing, _prompt)
        upsert_server(server)
    except ValueError as e:
        print(str(e))
        return 1
    print(f"Saved MCP server: {server['name']}")
    print(_FROM_WHEN)
    return 0


def delete_cli(name: str) -> int:
    """Delete a global MCP server by name."""
    try:
        deleted = delete_server(name)
    except ValueError as e:
        print(str(e))
        return 1
    if not deleted:
        print(f"MCP server not found: {name}")
        return 1
    print(f"Deleted MCP server: {name}")
    print(_FROM_WHEN)
    return 0


def list_for_agent_cli(agent_path: str) -> int:
    """List MCP servers configured in a specific agent's config."""
    servers, config_file, error = load_agent_mcp_servers(agent_path)
    if error:
        print(f"Error: {error}")
        return 1

    if not servers:
        print(f"No MCP servers configured in {config_file}")
        return 0

    assert config_file is not None
    print(f"MCP servers in {config_file.name}:")
    print("-" * 50)
    for i, server in enumerate(servers, 1):
        if isinstance(server, dict):
            server_name = server.get("name", f"server-{i}")
            server_type = server.get("transport", server.get("type", "?"))
            command = server.get("command", "")
            url = server.get("url", "")
            print(f"  {i}. {server_name}")
            print(f"     Type: {server_type}")
            if command:
                print(f"     Command: {command}")
            if url:
                print(f"     URL: {url}")
            args = server.get("args", [])
            if args:
                print(f"     Args: {args}")
            env = server.get("env", {})
            if env:
                print(f"     Env vars: {', '.join(env.keys())}")
            headers = server.get("headers", {})
            if headers:
                print(f"     Headers: {', '.join(headers.keys())}")
        else:
            print(f"  {i}. {server}")
        print()

    return 0


def mcp_cli(args: argparse.Namespace) -> int:
    """Run ``kt mcp``; without an action, print its help."""
    match args.mcp_command:
        case "list":
            return list_for_agent_cli(args.agent)
        case "logout":
            return logout_cli(args.name, args.agent)
    build_parser("mcp").parse_args(["mcp", "--help"])
    return 0
