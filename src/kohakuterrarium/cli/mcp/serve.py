"""Standalone MCP lifecycle commands; output never implies unverified readiness."""

import json
import os
import re
from pathlib import Path

from kohakuterrarium.cli.mcp.setup import setup_cli, way_in
from kohakuterrarium.cli.program_download import (
    show_progress,
    tell_download,
)
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.words.layout import facts
from kohakuterrarium.hosting.records import workspace_identity
from kohakuterrarium.hosting.tunnel.cloudflared.program import (
    ProgramError,
    kept_program,
)
from kohakuterrarium.hosting.tunnel.cloudflared.release import RELEASE, SOURCE
from kohakuterrarium.mcp_server.endpoint import EndpointStore
from kohakuterrarium.mcp_server.management import manage
from kohakuterrarium.mcp_server.migration import migrate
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
_NOT_SEEN = (
    "Whether your public address leads here cannot be seen from this computer. Try it "
    "with your MCP client."
)
_NOT_CONNECTED = (
    "It runs on this computer, but the tunnel is not connected yet. It keeps trying; "
    "see how it is with: kt mcp-serve status"
)
_REPLACE = "The address is a new one: replace the URL in ChatGPT."
_SHARED = (
    "KT's own page has this address open too, so an agent may reach either of the two; "
    "to stop the other one, press Close under Settings > Phone and remote."
)
_SHARED_NGROK = (
    "KT's own page has this address open too, and ngrok leads it to only one of the "
    "two; to stop the other one, press Close under Settings > Phone and remote."
)


def _how_to_connect(record) -> str:
    """What the client is given: the private URL, or the tunnel to choose."""
    if record.tunnel == "openai":
        tunnel = (
            "There is no URL in this mode. In ChatGPT, choose Tunnel under Connection "
            "and this tunnel:"
        )
        return f"{say(tunnel)}\n{record.openai_tunnel_id}"
    if record.url is None:
        raise ValueError(
            "There is no address yet; every start gives a new one. See kt mcp-serve status"
        )
    return record.url


def _fetch_program(store: EndpointStore, *, quiet: bool) -> None:
    """Download cloudflared unless it is there; `quiet`: nothing is printed."""
    program = kept_program(store.home_dir)
    if program.present:
        return
    if not program.available:
        raise RuntimeError(
            "There is no cloudflared for this computer; choose another way: "
            "kt mcp-serve setup"
        )
    if not quiet:
        tell_download(f"cloudflared {RELEASE}", SOURCE, program.size)
    try:
        program.download((lambda _done, _size: None) if quiet else show_progress)
    except ProgramError as exc:
        failed = "cloudflared was not downloaded: {reason}"
        raise RuntimeError(say(failed, reason=reason(exc.reason))) from exc
    finally:
        if not quiet:
            print()


def _get_ready_to_open(store: EndpointStore, args) -> None:
    """Fetch what the next start needs and KT can get."""
    again = args.mcp_serve_command == "restart"
    if is_running(store) and not again:
        return
    temporary = getattr(args, "temporary", False)
    record, _ = next_start(store, temporary=temporary, again=again)
    if record.tunnel != "cloudflare_quick":
        return
    _fetch_program(store, quiet=args.json)
    if not args.json:
        opening = "Opening a temporary address; this can take a minute ..."
        print(say(opening), flush=True)


def _print_connection(store: EndpointStore, *, replaced: bool) -> None:
    """The URL or tunnel of a run that is ready, and what to do with it."""
    record = connection(store)
    if record.url is None:
        print(_how_to_connect(record))
        return
    print(say("URL for the connection, keep it private: {url}", url=record.url))
    if record.tunnel == "cloudflare_quick":
        print(say(_REPLACE if replaced else _IN_CHATGPT))
        print(say(_TEMPORARY))


def _register_current_folder(store: EndpointStore) -> str | None:
    """Make the folder ``start`` runs in a workspace; what to say about it.

    The home folder, the top of a drive and what lies inside a workspace are not
    added.
    """
    here = Path.cwd()
    identity = Path(workspace_identity(here))
    entries = store.registry.read()
    if identity in (Path(workspace_identity(Path.home())), Path(identity.anchor)):
        return None if entries else say(_NO_WORKSPACE)
    if any(identity.is_relative_to(entry.path) for entry in entries.values()):
        return None
    base = re.sub(r"[^A-Za-z0-9_.-]+", "-", here.name).strip("-_.")[:60] or "workspace"
    name, number = base, 2
    while name in entries:
        name, number = f"{base}-{number}", number + 1
    try:
        manage(store, "add", name=name, path=here)
    except (RuntimeError, ValueError, OSError) as exc:
        failed = "This folder was not registered as a workspace: {reason}"
        return say(failed, reason=reason(exc))
    return say("This folder is now the workspace {name}.", name=name)


def _print_rotated(store: EndpointStore) -> None:
    print(say("The secret part of the URL is a new one. The server stays stopped."))
    print(f"  {say('settings in')}: {store.home_dir}")
    commands = {"start": "kt mcp-serve start", "url": "kt mcp-serve url"}
    then = (
        "Start it with {start}. ChatGPT needs no change."
        if store.load().tunnel == "openai"
        else "Start it with {start}, see the new URL with {url}, and put it into your "
        "MCP clients."
    )
    print(say(then, **commands))


def _print_state(result: dict) -> None:
    """How the server is and what it runs with, a line each."""
    management = result.get("management") or {}
    setups = [
        settings
        and say("{way}; port: {port}", way=way_in(settings), port=settings["port"])
        for settings in (result.get("active"), result.get("configured"))
    ]
    rows = (
        ("MCP server", say(result["state"])),
        ("reachable on this computer", _yes(result.get("local_ready"))),
        ("reachable from outside", _outside(result)),
        ("workspaces", say(management.get("state") or "")),
        ("runs with", setups[0]),
        ("set up", setups[1]),
        ("settings in", result["home_dir"]),
    )
    print("\n".join(facts(((say(name), value) for name, value in rows), indent="")))
    if management.get("error"):
        print(reason(management["error"]))


def _yes(whether: object) -> str:
    return say("yes" if whether else "no")


def _is_not_seen(result: dict) -> bool:
    """Whether it runs behind an address of the user's own that KT cannot reach."""
    runs = result.get("tunnel") == "external" and result.get("local_ready")
    return bool(runs) and not result.get("public_ready")


def _outside(result: dict) -> str:
    is_not_seen = _is_not_seen(result)
    return say("not known") if is_not_seen else _yes(result.get("public_ready"))


def _print_hints(command: str, result: dict) -> None:
    """What there is to do about the state of the server."""
    if not result.get("active") and not result.get("configured"):
        nothing = "Nothing is set up; kt mcp-serve start opens a temporary address."
        print(say(nothing))
    if command == "status" and result.get("address_changed"):
        print(say(_REPLACE), say("See it with: {command}", command="kt mcp-serve url"))
    if result.get("restart_required"):
        waiting = "Changed settings that wait for a restart ({command}):"
        print(say(waiting, command="kt mcp-serve restart"))
        for key, change in result["pending_changes"].items():
            print(f"  {key}: {change['running']} -> {change['configured']}")
    if result.get("address_shared"):
        print(say(_SHARED_NGROK if result["tunnel"] == "ngrok" else _SHARED))
    starts = command in {"start", "restart"}
    if starts and _is_not_seen(result):
        print(say(_NOT_SEEN))
    elif starts and result.get("local_ready") and not result.get("public_ready"):
        print(say(_NOT_CONNECTED))
    if result.get("error"):
        print(reason(result["error"]))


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
                    say(
                        "Moved. The connection has a new URL: start the server and give "
                        "the URL to your MCP client."
                    )
                )
            return 0
        if command == "url":
            print(_how_to_connect(connection(store, configured=args.configured)))
            return 0
        folder_note = None
        if command == "start":
            _get_ready_to_open(store, args)
            folder_note = _register_current_folder(store)
            result = start(store, temporary=args.temporary, wait=args.wait)
        elif command == "restart":
            _get_ready_to_open(store, args)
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
            _print_rotated(store)
        else:
            _print_state(result)
            if folder_note:
                print(folder_note)
            _print_hints(command, result)
            if command in {"start", "restart"} and result.get("state") == "ready":
                _print_connection(
                    store,
                    replaced=command == "restart"
                    or bool(result.get("address_changed")),
                )
        return (
            0
            if command not in {"start", "restart"} or result.get("state") == "ready"
            else 1
        )
    except (ValueError, OSError, RuntimeError) as exc:
        if getattr(args, "json", False):
            print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        else:
            print(say("Error: {error}", error=reason(exc)))
        return 1
