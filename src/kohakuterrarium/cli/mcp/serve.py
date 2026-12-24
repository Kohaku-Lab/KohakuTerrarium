"""Standalone MCP lifecycle commands; output never implies unverified readiness."""

import json
import os
import re
from pathlib import Path

from kohakuterrarium.cli.mcp.setup import setup_cli, way_in
from kohakuterrarium.cli.program_download import (
    agreed_to_download,
    show_progress,
)
from kohakuterrarium.cli.words import say
from kohakuterrarium.mcp_server.endpoint import EndpointStore
from kohakuterrarium.mcp_server.management import manage
from kohakuterrarium.mcp_server.migration import migrate
from kohakuterrarium.mcp_server.records import workspace_identity
from kohakuterrarium.mcp_server.service import (
    connection,
    is_running,
    next_start,
    restart,
    rotate,
    start,
    status,
    stop,
)
from kohakuterrarium.serving.tunnel.cloudflared.program import (
    ProgramError,
    kept_program,
)
from kohakuterrarium.serving.tunnel.cloudflared.release import RELEASE, SOURCE
from kohakuterrarium.utils.logging import enable_file_logging

_IN_CHATGPT = (
    "In ChatGPT: Plugins > + > Add custom MCP server; paste the URL as Server URL and "
    "choose No authentication."
)
_TEMPORARY = (
    "This address is a new one at every start. For daily use, set up a fixed one: "
    "kt mcp-serve setup"
)


_NO_WORKSPACE = (
    "There is no workspace yet: run kt mcp-serve start in the folder of your project, "
    "or kt mcp-serve workspace add NAME PATH."
)
_NOT_REACHED = (
    "It runs on this computer, but the public address does not answer yet. It keeps "
    "trying; see how it is with: kt mcp-serve status"
)
_NOT_CONNECTED = (
    "It runs on this computer, but the tunnel is not connected yet. It keeps trying; "
    "see how it is with: kt mcp-serve status"
)
_REPLACE = "The address is a new one: replace the URL in ChatGPT."
_SHARED = (
    "KT's own page has this address open too, so an agent may reach either of the two; "
    "to stop the other one, press Close under Settings > Use from outside."
)
_SHARED_NGROK = (
    "KT's own page has this address open too, and ngrok leads it to only one of the "
    "two; to stop the other one, press Close under Settings > Use from outside."
)


def _how_to_connect(record) -> str:
    """What the client is given: the private URL, or the tunnel to choose."""
    if record.tunnel == "openai":
        return (
            "No URL in this mode. In ChatGPT, choose Tunnel under Connection and this "
            f"tunnel:\n{record.openai_tunnel_id}"
        )
    if record.url is None:
        raise ValueError(
            "There is no address yet; every start gives a new one. See kt mcp-serve status"
        )
    return record.url


def _have_program(store: EndpointStore, *, allowed: bool, ask: bool) -> bool:
    """Whether cloudflared is there, after downloading it if the user agrees."""
    program = kept_program(store.home_dir)
    if program.present:
        return True
    if not program.available:
        raise RuntimeError(
            "There is no cloudflared for this computer; choose another way: "
            "kt mcp-serve setup"
        )
    name = f"cloudflared {RELEASE}"
    unasked = (
        "Not downloaded. Run this in a terminal to answer, or add --download to agree."
    )
    if not allowed:
        if not ask:
            raise RuntimeError(f"{name} from {SOURCE} is needed. {unasked}")
        if not agreed_to_download(name, SOURCE, program.size, say(unasked)):
            return False
    try:
        program.download(show_progress if ask else lambda _done, _size: None)
    except ProgramError as exc:
        raise RuntimeError(f"cloudflared was not downloaded: {exc.reason}") from exc
    finally:
        if ask:
            print()
    return True


def _ready_to_open(store: EndpointStore, args) -> bool:
    """Whether what the next start needs is there; asks for what KT can get."""
    again = args.mcp_serve_command == "restart"
    if is_running(store) and not again:
        return True
    temporary = getattr(args, "temporary", False)
    record, _ = next_start(store, temporary=temporary, again=again)
    if record.tunnel != "cloudflare_quick":
        return True
    if not _have_program(store, allowed=args.download, ask=not args.json):
        return False
    if not args.json:
        print("Opening a temporary address; this can take a minute ...", flush=True)
    return True


def _print_connection(store: EndpointStore, *, replaced: bool) -> None:
    """The URL or tunnel of a run that is ready, and what to do with it."""
    record = connection(store)
    if record.url is None:
        print(_how_to_connect(record))
        return
    print("Connection URL (keep private): " + record.url)
    if record.tunnel == "cloudflare_quick":
        print(_REPLACE if replaced else _IN_CHATGPT)
        print(_TEMPORARY)


def _register_current_folder(store: EndpointStore) -> str | None:
    """Make the folder ``start`` runs in a workspace; what to say about it.

    The home folder, the top of a drive and what lies inside a workspace are not
    added.
    """
    here = Path.cwd()
    identity = Path(workspace_identity(here))
    entries = store.registry.read()
    if identity in (Path(workspace_identity(Path.home())), Path(identity.anchor)):
        return None if entries else _NO_WORKSPACE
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
            if not _ready_to_open(store, args):
                return 1
            folder_note = _register_current_folder(store)
            result = start(store, temporary=args.temporary, wait=args.wait)
        elif command == "restart":
            if not _ready_to_open(store, args):
                return 1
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
            if store.load().tunnel != "openai":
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
                    print(f"{label}: {way_in(settings)}; port: {settings['port']}")
            if not result.get("active") and not result.get("configured"):
                print(
                    "Nothing is set up; kt mcp-serve start opens a temporary address."
                )
            if command == "status" and result.get("address_changed"):
                print(_REPLACE + " See it with: kt mcp-serve url")
            if result.get("restart_required"):
                print("Pending setup settings; stop and start to apply:")
                for key, change in result["pending_changes"].items():
                    print(f"  {key}: {change['running']!r} -> {change['configured']!r}")
            if result.get("address_shared"):
                print(_SHARED_NGROK if result["tunnel"] == "ngrok" else _SHARED)
            starts = command in {"start", "restart"}
            if starts and result.get("local_ready") and not result.get("public_ready"):
                openai = result["tunnel"] == "openai"
                print(_NOT_CONNECTED if openai else _NOT_REACHED)
            if result.get("error"):
                print(result["error"])
            if starts and result.get("public_ready"):
                _print_connection(
                    store,
                    replaced=command == "restart"
                    or bool(result.get("address_changed")),
                )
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
