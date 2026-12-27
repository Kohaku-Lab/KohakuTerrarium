"""CLI MCP management — global registry CRUD, per-agent listing and logout.

Delegates global and per-agent MCP operations to the canonical parser
:mod:`kohakuterrarium.studio.identity.mcp.servers`.
"""

import argparse
import asyncio
import os
import re

from kohakuterrarium import mcp
from kohakuterrarium.cli.commands import build_parser
from kohakuterrarium.cli.config.prompts import prompt as _prompt
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.words.layout import facts
from kohakuterrarium.core.config.creature_servers import (
    CONFIG,
    EVERYONE,
    PROJECT,
    servers_of,
)
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.config.mcp_shapes import line_of
from kohakuterrarium.errors import KTError, MCPConfigError
from kohakuterrarium.mcp.client import MCPServerConfig
from kohakuterrarium.mcp.entry.pasted import PROGRAMS as _PROGRAMS
from kohakuterrarium.studio.identity.mcp.form import offered, save_all
from kohakuterrarium.studio.identity.mcp.managed import try_server
from kohakuterrarium.studio.identity.mcp.servers import (
    delete_server,
    find_server,
    load_servers,
    mcp_config_path,
    prompt_server_dict,
    upsert_server,
)
from kohakuterrarium.utils.deferred import deferred

servers_for = deferred(
    "kohakuterrarium.studio.persistence.projects.servers:servers_for"
)
projects_path = deferred(
    "kohakuterrarium.studio.persistence.projects.store:projects_path"
)
records_in = deferred("kohakuterrarium.studio.persistence.projects.store:records_in")
_FROM_WHEN = "Running creatures follow with their next message."
_PASTE = (
    "Paste the JSON, the command or the address that the README of the server gives, "
    "then an empty line. Only Enter: answer questions about each field instead."
)
_WHOSE = {
    EVERYONE: "for every creature",
    PROJECT: "for the project of this folder",
    CONFIG: "from its config",
}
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
            _tell_unknown(name)
            return 1
        mcp.oauth.logout(MCPServerConfig.from_entry(entry))
    except Exception:
        failed = (
            "The sign-in could not be removed. Look at the settings of the server and "
            "at the password store of this system."
        )
        print(say(failed))
        return 1
    done = (
        "The sign-in for {name} is removed from this computer. Sessions that are open "
        "keep it until they start again."
    )
    print(say(done, name=name))
    return 0


def list_cli() -> int:
    """Show the global ``mcp_servers.yaml`` registry."""
    servers = load_servers()
    print(say("MCP servers are kept in {path}", path=mcp_config_path()))
    if not servers:
        command = "kt config mcp add"
        print(say("There is no MCP server yet. Add one: {command}", command=command))
        return 0
    print()
    for server in servers:
        print(f"- {server.get('name', '')}")
        print("\n".join(_of_server(server)))
    return 0


def _of_server(server: dict) -> list[str]:
    """What is set for a server, one line each; of secrets only the names."""
    limit = server.get("connect_timeout")
    rows = (
        ("transport", server.get("transport") or server.get("type") or "stdio"),
        ("command", server.get("command")),
        ("arguments", line_of(list(map(str, server.get("args") or [])))),
        ("address", server.get("url")),
        ("time limit", limit and say("{seconds} s", seconds=limit)),
        ("environment", ", ".join(server.get("env") or {})),
        ("headers", ", ".join(server.get("headers") or {})),
    )
    return facts(((say(name), value or "") for name, value in rows))


def _tell_unknown(name: str) -> None:
    print(say("There is no MCP server {name}.", name=name))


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
    print(say(_PASTE))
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
        print(reason(e))
        return 1
    left = {}
    if offer.blanks:
        print(say("The README leaves these to you. Enter keeps what it says."))
        for at, blank in enumerate(offer.blanks):
            where = " ".join(filter(None, (blank.server, blank.field, blank.key)))
            left[at] = _prompt(where, blank.value)
    servers = offer.filled([left[at] for at in range(len(offer.blanks))])
    if name and len(servers) == 1:
        servers[0]["name"] = name
    try:
        save_all(servers)
    except ValueError as e:
        print(reason(e))
        return 1
    for server in servers:
        print(say("Saved MCP server: {name}", name=server["name"]))
        test = f"kt config mcp test {server['name']}"
        print(say("Try it: {command}", command=test))
    print(say(_FROM_WHEN))
    return 0


def test_cli(name: str) -> int:
    """Start a server once and show its tools, or why it does not work."""
    starting = "Starting {name}. A first start may download it."
    print(say(starting, name=name), flush=True)
    try:
        result = asyncio.run(try_server(name))
    except LookupError as e:
        print(reason(e))
        return 1
    if not result["ok"]:
        print(reason(result["error"]))
        return 1
    works = "{name} works. Its tools ({count}):"
    print(say(works, name=name, count=result["tool_count"]))
    for tool in result["tools"]:
        print(f"  {tool}")
    return 0


def _ask(label: str, default: str = "") -> str:
    return _prompt(say(label), default)


def add_or_update_cli(name: str | None) -> int:
    """Interactively add or update a global MCP server."""
    existing = find_server(name) if name else None
    try:
        server = prompt_server_dict(existing, _ask)
        upsert_server(server)
    except ValueError as e:
        print(reason(e))
        return 1
    print(say("Saved MCP server: {name}", name=server["name"]))
    print(say(_FROM_WHEN))
    return 0


def delete_cli(name: str) -> int:
    """Delete a global MCP server by name."""
    try:
        deleted = delete_server(name)
    except ValueError as e:
        print(reason(e))
        return 1
    if not deleted:
        _tell_unknown(name)
        return 1
    print(say("Deleted MCP server: {name}", name=name))
    print(say(_FROM_WHEN))
    return 0


def list_for_agent_cli(agent_path: str) -> int:
    """List the MCP servers a creature starts with in this folder: its own, those of the
    project of the folder, and those for every one."""
    try:
        project = servers_for(records_in(projects_path()), "", os.getcwd())
        config = load_agent_config(agent_path)
        servers = servers_of(config, project=project).values()
    except (KTError, OSError, ValueError) as e:
        print(say("Error: {error}", error=reason(e)))
        return 1
    if not servers:
        print(say("{name} has no MCP server.", name=agent_path))
        return 0
    print(say("MCP servers of {name}:", name=agent_path))
    for server in servers:
        whose = say(_WHOSE[server.source])
        off = "" if server.enabled else f" · {say('off for this creature')}"
        print(f"  {server.name or '?'} ({whose}{off})")
        print("\n".join(f"   {line}" for line in _of_server(server.entry)))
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
