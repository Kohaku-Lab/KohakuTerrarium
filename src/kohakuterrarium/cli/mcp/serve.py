"""Standalone MCP lifecycle commands; output never implies unverified readiness."""

import json
import os
import re
from pathlib import Path

from kohakuterrarium.cli.mcp.setup import setup_cli
from kohakuterrarium.mcp_server.endpoint import EndpointStore
from kohakuterrarium.mcp_server.management import manage
from kohakuterrarium.mcp_server.migration import migrate
from kohakuterrarium.mcp_server.records import workspace_identity
from kohakuterrarium.utils.logging import enable_file_logging
from kohakuterrarium.mcp_server.service import (
    connection,
    restart,
    rotate,
    start,
    status,
    stop,
)


def _how_to_connect(record) -> str:
    """What the client is given: the private URL, or the tunnel to choose."""
    return record.url or (
        "No URL in this mode. In ChatGPT, choose Tunnel under Connection and this tunnel:"
        f"\n{record.openai_tunnel_id}"
    )


def _register_current_folder(store: EndpointStore) -> str | None:
    """Make the folder ``start`` runs in a workspace; what to say about it.

    The home folder, the top of a drive and what lies inside a workspace are not
    added.
    """
    here = Path.cwd()
    identity = Path(workspace_identity(here))
    if identity in (Path(workspace_identity(Path.home())), Path(identity.anchor)):
        return None
    entries = store.registry.read()
    if any(identity.is_relative_to(entry.path) for entry in entries.values()):
        return None
    base = re.sub(r"[^A-Za-z0-9_.-]+", "-", here.name).strip("-_.")[:60] or "workspace"
    name, number = base, 2
    while name in entries:
        name, number = f"{base}-{number}", number + 1
    try:
        manage(store, "add", name=name, path=here)
    except (RuntimeError, ValueError, OSError) as exc:
        return f"This folder was not registered as a workspace: {exc}"
    return f"This folder is now the workspace {name}."


def mcp_serve_cli(args) -> int:
    try:
        if args.home_dir:
            os.environ["KT_CONFIG_DIR"] = str(args.home_dir.expanduser().resolve())
            enable_file_logging()
        store = EndpointStore(args.home_dir)
        command = args.mcp_serve_command
        if command == "setup":
            return setup_cli(args, store)
        if command in {"workspace", "migrate"}:
            if command == "migrate":
                result = migrate(
                    store, args.workspace, args.name, args.legacy_state_dir
                )
            else:
                result = manage(
                    store,
                    args.workspace_command,
                    name=getattr(args, "name", None),
                    path=getattr(args, "path", None),
                    force=getattr(args, "force", False),
                )
            print(
                json.dumps(result, ensure_ascii=False, indent=None if args.json else 2)
            )
            if command == "migrate" and not args.json:
                print(
                    "New endpoint credentials created. Start the endpoint and register its new URL in your MCP client."
                )
            return 0
        if command == "url":
            print(_how_to_connect(connection(store, configured=args.configured)))
            return 0
        folder_note = None
        if command == "start":
            store.load()
            folder_note = _register_current_folder(store)
            result = start(
                store,
                wait=args.wait,
            )
        elif command == "restart":
            result = restart(store, wait=args.wait)
        elif command == "stop":
            result = stop(store)
        elif command == "rotate":
            result = rotate(store)
        else:
            result = status(store)
        if args.json:
            print(json.dumps(result, ensure_ascii=False))
        elif command == "rotate":
            print("MCP secret rotated; endpoint remains stopped.")
            print(f"Configuration environment: {result['home_dir']}")
            if store.load().url:
                print(
                    "Use 'kt mcp-serve start' to start and 'kt mcp-serve url' to copy "
                    "the new URL (use the same --home-dir). Update your MCP clients."
                )
            else:
                print("Use 'kt mcp-serve start' to start. ChatGPT needs no change.")
        else:
            print(
                f"MCP: {result['state']}; local={result.get('local_ready', False)}; public={result.get('public_ready', False)}"
            )
            print(f"Configuration environment: {result['home_dir']}")
            if folder_note:
                print(folder_note)
            management = result.get("management")
            if management:
                print(f"Management: {management['state']}")
                if management.get("error"):
                    print(management["error"])
            for label, settings in (
                ("Running", result.get("active")),
                ("Configured", result.get("configured")),
            ):
                if settings:
                    way = (
                        f"tunnel={settings['openai_tunnel_id']}"
                        if settings["tunnel"] == "openai"
                        else f"origin={settings['public_origin']}"
                    )
                    print(
                        f"{label}: mode={settings['tunnel']}; {way}; port={settings['port']}"
                    )
            if result.get("restart_required"):
                print("Pending setup settings; stop and start to apply:")
                for key, change in result["pending_changes"].items():
                    print(f"  {key}: {change['running']!r} -> {change['configured']!r}")
            if result.get("error"):
                print(result["error"])
            if command in {"start", "restart"} and result.get("public_ready"):
                record = connection(store)
                private = "Connection URL (keep private): " if record.url else ""
                print(private + _how_to_connect(record))
        return (
            0
            if command not in {"start", "restart"}
            or (result.get("public_ready") and result.get("state") == "ready")
            else 1
        )
    except (ValueError, OSError, RuntimeError) as exc:
        if getattr(args, "json", False):
            print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        else:
            print(f"MCP: {exc}")
        return 1
