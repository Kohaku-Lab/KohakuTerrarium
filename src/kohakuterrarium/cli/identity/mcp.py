"""CLI MCP management — global registry CRUD, per-agent listing and logout.

Delegates global and per-agent MCP operations to the canonical parser
:mod:`kohakuterrarium.studio.identity.mcp.servers`.
"""

import argparse
from pathlib import Path
from typing import Any

from kohakuterrarium import mcp
from kohakuterrarium.cli.commands import build_parser
from kohakuterrarium.cli.config.prompts import prompt as _prompt
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.mcp.client import MCPServerConfig
from kohakuterrarium.studio.identity.mcp import found
from kohakuterrarium.studio.identity.mcp.servers import (
    delete_server,
    find_server,
    load_agent_mcp_servers,
    load_servers,
    mcp_config_path,
    prompt_server_dict,
    upsert_server,
)

_FROM_WHEN = "Creatures that run now keep the servers they started with."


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
        if server.get("folder"):
            print(f"  only in:   {server['folder']}")
        if server.get("connect_timeout") not in (None, ""):
            print(f"  timeout:   {server.get('connect_timeout')}s")
        if server.get("env"):
            print(f"  env keys:  {list((server.get('env') or {}).keys())}")
        if server.get("headers"):
            print(f"  headers:   {list((server.get('headers') or {}).keys())}")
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


def found_cli(names: list[str], everything: bool) -> int:
    """List the servers of Claude Code or Codex in this folder, or take them over."""
    offer = found.find([Path.cwd()])
    servers = offer["servers"]
    if not names and not everything:
        _print_found(offer)
        return 0
    unknown = sorted(set(names) - {one["name"] for one in servers})
    if unknown:
        print(f"Not found here: {', '.join(unknown)}")
        return 1
    chosen = [one for one in servers if one["name"] in names or not names]
    for one in chosen:
        if one["why_not"]:
            print(f"KT cannot use {one['name']}: {one['why_not']}")
    ids = [one["id"] for one in chosen if names or not one["off"]]
    taken = found.take_over([Path.cwd()], ids)
    if not taken:
        print("Nothing to take over.")
        return 1 if names else 0
    print(f"Saved MCP servers: {', '.join(taken)}")
    if missing := sorted({name for one in chosen for name in one["missing"]}):
        print(f"Set these variables before you start KT: {', '.join(missing)}")
    print(_FROM_WHEN)
    return 0


def _print_found(offer: dict[str, Any]) -> None:
    for one in offer["servers"]:
        print(f"- {one['name']}  ({one['transport']})")
        print(f"  runs:      {one['target']}")
        print(f"  from:      {one['file']}")
        print(f"  for:       {one['folder'] or 'every project'}")
        for label, listed in (
            ("missing:  ", one["missing"]),
            ("left out: ", one["left_out"]),
        ):
            if listed:
                print(f"  {label} {', '.join(listed)}")
        if one["why_not"]:
            print(f"  KT cannot use it: {one['why_not']}")
        elif one["off"]:
            print("  turned off there")
    if offer["servers"]:
        print("\nTake over: kt config mcp found NAME ..., or --all")
    else:
        print("No servers here that KT does not have.")
    for row in offer["others"]:
        parts = [f"agents: {', '.join(row['agents'])}"] if row["agents"] else []
        parts += [f"{key}: {row[key]}" for key in ("hooks", "rules") if row[key]]
        place = row["folder"] or "every project"
        print(f"Also for {place}, not taken over: {'; '.join(parts)}")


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
