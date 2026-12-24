"""Options of ``kt mcp`` and ``kt mcp-serve``."""

import argparse
from pathlib import Path
from typing import Any

# What a user calls a way in, and the name it is saved under.
MODE_NAMES = {
    "cloudflare-quick": "cloudflare_quick",
    "ngrok": "ngrok",
    "cloudflare-fixed": "cloudflare",
    "openai": "openai",
    "external": "external",
}


def add_mcp(subparsers: Any) -> None:
    parser = subparsers.add_parser("mcp", help="MCP server management")
    mcp_sub = parser.add_subparsers(dest="mcp_command")
    mcp_logout_parser = mcp_sub.add_parser(
        "logout", help="Clear local MCP OAuth credentials"
    )
    mcp_logout_parser.add_argument("name", help="MCP server name")
    mcp_logout_parser.add_argument(
        "--agent", default=None, help="Creature config instead of global registry"
    )
    mcp_list_parser = mcp_sub.add_parser(
        "list", help="List MCP servers from creature config"
    )
    mcp_list_parser.add_argument(
        "--agent", required=True, help="Path to creature config folder"
    )


def add_mcp_serve_subparser(subparsers):
    parser = subparsers.add_parser(
        "mcp-serve", help="Run KT tools as an authenticated remote MCP server"
    )
    commands = parser.add_subparsers(dest="mcp_serve_command", required=True)
    for command in (
        "setup",
        "start",
        "restart",
        "stop",
        "status",
        "url",
        "rotate",
        "migrate",
        "workspace",
    ):
        child = commands.add_parser(command)
        if command == "workspace":
            actions = child.add_subparsers(dest="workspace_command", required=True)
            for operation in ("add", "list", "remove"):
                action = actions.add_parser(operation)
                action.add_argument("--home-dir", type=Path)
                action.add_argument("--json", action="store_true")
                if operation != "list":
                    action.add_argument("name")
                if operation == "add":
                    action.add_argument("path", type=Path)
                if operation == "remove":
                    action.add_argument("--force", action="store_true")
            continue
        child.add_argument(
            "--home-dir",
            type=Path,
            help="KT configuration environment (defaults to KT_CONFIG_DIR)",
        )
        if command == "migrate":
            child.add_argument(
                "--workspace",
                type=Path,
                required=True,
                help="Stopped legacy workspace to import",
            )
            child.add_argument(
                "--name", required=True, help="Registered workspace name"
            )
            child.add_argument("--legacy-state-dir", type=Path)
        if command == "url":
            child.add_argument(
                "--configured",
                action="store_true",
                help="Show the saved URL for the next start",
            )
        if command != "url":
            child.add_argument(
                "--json",
                action="store_true",
                help="Print status JSON without credentials",
            )
        if command in {"start", "restart"}:
            child.add_argument(
                "--wait",
                type=float,
                help="Seconds to wait until the public address answers (1-120). "
                "Without it, until a fixed address failed a few times, at most 30; "
                "for a temporary address 120",
            )
            child.add_argument(
                "--download",
                action="store_true",
                help="Get cloudflared for a temporary address without asking",
            )
        if command == "start":
            child.add_argument(
                "--temporary",
                action="store_true",
                help="Open a temporary Cloudflare address, also when another way is "
                "set up; the setup stays as it is",
            )
        if command == "setup":
            add_setup_arguments(child)


def add_setup_arguments(parser):
    parser.add_argument("--non-interactive", action="store_true")
    parser.add_argument(
        "--mode",
        choices=(*MODE_NAMES, "cloudflare"),
        help="cloudflare-quick: a temporary address, to try it out; ngrok: the fixed "
        "address of an ngrok account; cloudflare-fixed (or cloudflare): a name of your "
        "own domain; openai: OpenAI's own tunnel, for ChatGPT only; external: an HTTPS "
        "address you run yourself",
    )
    parser.add_argument(
        "--origin",
        help="Stable HTTPS origin, without the MCP path (not for cloudflare-quick and "
        "openai)",
    )
    parser.add_argument("--port", type=int)
    parser.add_argument("--ngrok-bin")
    parser.add_argument("--cloudflared-bin")
    parser.add_argument("--cloudflare-tunnel-id")
    parser.add_argument("--cloudflare-credentials", type=Path)
    parser.add_argument("--tunnel-client-bin", help="OpenAI's tunnel-client program")
    parser.add_argument("--openai-tunnel-id", help="ID of the tunnel made at OpenAI")
    parser.add_argument(
        "--openai-key-file", type=Path, help="File that holds the OpenAI key alone"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--probe-proxy", help="Local HTTP proxy for public readiness checks"
    )
    group.add_argument("--clear-probe-proxy", action="store_true")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--ngrok-config", type=Path)
    group.add_argument("--clear-ngrok-config", action="store_true")
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--config", type=Path, help="MCP tools and delegation configuration"
    )
    group.add_argument("--clear-config", action="store_true")
    parser.add_argument("--import-connection", type=Path, help=argparse.SUPPRESS)
