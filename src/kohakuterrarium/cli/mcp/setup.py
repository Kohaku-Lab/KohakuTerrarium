"""Interactive and scriptable setup for a workspace's standalone MCP server."""

import json
import sys
from pathlib import Path

from kohakuterrarium.cli.parser.mcp import MODE_NAMES
from kohakuterrarium.mcp_server.endpoint import NO_ORIGIN
from kohakuterrarium.mcp_server.setup import SetupSession
from kohakuterrarium.utils.console import is_terminal

# Every way in, by what it needs, in the order they are offered.
_WAYS = (
    ("cloudflare-quick", "to try it out: a temporary address, no account needed"),
    ("ngrok", "a fixed address: a free account at ngrok"),
    ("cloudflare-fixed", "a fixed address: your own domain at Cloudflare"),
    ("openai", "no public address, for ChatGPT only: a tunnel and a key at OpenAI"),
    ("external", "an HTTPS address that you run yourself, such as a reverse proxy"),
)
_SHOWN = {saved: shown for shown, saved in MODE_NAMES.items()}


def _choose_way(current: str) -> str:
    """Ask for a way by number or name; returns the name it is saved under."""
    print("How should ChatGPT or another client reach this computer?")
    for number, (name, needs) in enumerate(_WAYS, 1):
        print(f"  {number}  {needs} ({name})")
    answer = _prompt("Way, by number or name", _SHOWN[current])
    if answer.isdecimal() and 1 <= int(answer) <= len(_WAYS):
        answer = _WAYS[int(answer) - 1][0]
    try:
        return MODE_NAMES[_SHOWN.get(answer, answer)]
    except KeyError:
        names = ", ".join(name for name, _ in _WAYS)
        raise ValueError(f"The way is one of: {names}") from None


def _prompt(label, current=""):
    answer = input(f"{label} [{current}]: ").strip()
    return answer or current


def _path_prompt(label, current):
    answer = _prompt(
        label + " (empty keeps current; '-' restores default)", current or ""
    )
    return (None, True) if answer == "-" else (Path(answer) if answer else None, False)


def _wizard(store, original, options):
    defaults = original.summary() if original else {}
    print(f"Configuration environment: {store.process_directory}")
    mode = _choose_way(
        options["tunnel"] or defaults.get("tunnel") or MODE_NAMES[_WAYS[0][0]]
    )
    options["tunnel"] = mode
    if mode not in NO_ORIGIN:
        options["public_origin"] = (
            _prompt(
                "Public HTTPS origin",
                options["public_origin"] or defaults.get("public_origin") or "",
            )
            or None
        )
    options["port"] = int(
        _prompt(
            "Local port",
            str(
                options["port"]
                if options["port"] is not None
                else defaults.get("port", 8765)
            ),
        )
    )
    path = options["tools_config"] or (
        None if options["clear_tools_config"] else defaults.get("tools_config")
    )
    options["tools_config"], options["clear_tools_config"] = _path_prompt(
        "MCP configuration", "-" if options["clear_tools_config"] else path
    )
    if mode == "ngrok":
        options["ngrok_bin"] = _prompt(
            "ngrok executable",
            options["ngrok_bin"] or defaults.get("ngrok_bin", "ngrok"),
        )
        path = options["ngrok_config"] or (
            None if options["clear_ngrok_config"] else defaults.get("ngrok_config")
        )
        options["ngrok_config"], options["clear_ngrok_config"] = _path_prompt(
            "ngrok configuration", "-" if options["clear_ngrok_config"] else path
        )
    if mode == "cloudflare":
        options["cloudflared_bin"] = _prompt(
            "cloudflared executable",
            options["cloudflared_bin"]
            or defaults.get("cloudflared_bin", "cloudflared"),
        )
        options["cloudflare_tunnel_id"] = (
            _prompt(
                "Cloudflare tunnel UUID",
                options["cloudflare_tunnel_id"]
                or defaults.get("cloudflare_tunnel_id")
                or "",
            )
            or None
        )
        credentials = (
            options["cloudflare_credentials"]
            or defaults.get("cloudflare_credentials")
            or ""
        )
        options["cloudflare_credentials"] = (
            _prompt("Cloudflare tunnel credentials file", credentials) or None
        )
    if mode == "openai":
        for name, label, fallback in (
            ("tunnel_client_bin", "tunnel-client executable", "tunnel-client"),
            ("openai_tunnel_id", "OpenAI tunnel ID", ""),
            ("openai_key_file", "File with the OpenAI key", ""),
        ):
            saved = options[name] or defaults.get(name) or fallback
            options[name] = _prompt(label, saved) or None
    return options


def way_in(settings: dict) -> str:
    """One way in with the address or tunnel it leads through."""
    name = _SHOWN[settings["tunnel"]]
    if settings["tunnel"] == "openai":
        return f"{name}; tunnel: {settings['openai_tunnel_id']}"
    origin = settings["public_origin"] or "a new one at every start"
    return f"{name}; origin: {origin}"


def _new_connection(candidate) -> str:
    """What changes for the client when the way in is another one."""
    if candidate.public_origin:
        return (
            "Public origin changed: update the connection URL in ChatGPT after restart."
        )
    if candidate.tunnel == "cloudflare_quick":
        return "Every start gives a new connection URL: replace it in ChatGPT."
    return "No connection URL any more: after restart, choose the tunnel in ChatGPT."


def setup_cli(args, store) -> int:
    session = SetupSession.open(store)
    options = {
        "public_origin": args.origin,
        "tunnel": MODE_NAMES.get(args.mode, args.mode),
        "port": args.port,
        "ngrok_bin": args.ngrok_bin,
        "ngrok_config": args.ngrok_config,
        "cloudflared_bin": args.cloudflared_bin,
        "cloudflare_tunnel_id": args.cloudflare_tunnel_id,
        "cloudflare_credentials": args.cloudflare_credentials,
        "tunnel_client_bin": args.tunnel_client_bin,
        "openai_tunnel_id": args.openai_tunnel_id,
        "openai_key_file": args.openai_key_file,
        "probe_proxy": args.probe_proxy,
        "clear_probe_proxy": args.clear_probe_proxy,
        "tools_config": args.config,
        "clear_tools_config": args.clear_config,
        "clear_ngrok_config": args.clear_ngrok_config,
        "import_connection": args.import_connection,
    }
    interactive = is_terminal(sys.stdin) and not args.non_interactive and not args.json
    try:
        if interactive:
            options = _wizard(store, session.original, options)
        candidate = session.prepare(**options)
        if interactive:
            previous = session.original.summary() if session.original else {}
            print("\nConfiguration to save (setup does not start the service):")
            for key, value in candidate.summary().items():
                if key not in previous or previous[key] != value:
                    print(f"  {key}: {previous.get(key)!r} -> {value!r}")
            if previous and previous["public_origin"] != candidate.public_origin:
                print(_new_connection(candidate))
            print(
                "Existing instances keep their running settings until stopped and started again."
            )
            if input("Save configuration? [y/N]: ").strip().lower() not in {"y", "yes"}:
                print("Setup cancelled; no configuration was saved.")
                return 0
    except (EOFError, KeyboardInterrupt):
        print("\nSetup cancelled; no configuration was saved.")
        return 1
    # Cancellation of input is safe to describe as unsaved. Once committing,
    # interruption may occur after the atomic replace has already succeeded.
    result = session.save(candidate)
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(f"MCP configuration saved for {store.process_directory}.")
        print(f"Mode: {way_in(candidate.summary())}; local port: {candidate.port}")
        if result["origin_changed"]:
            print(_new_connection(candidate))
        if result["restart_required"]:
            print("Pending settings: run kt mcp-serve restart.")
        elif result["running"]:
            print("The existing instance is unchanged.")
        else:
            print(
                "Run kt mcp-serve start to go online, then "
                + (
                    "copy its private connection URL."
                    if candidate.tunnel != "openai"
                    else "choose the tunnel in ChatGPT."
                )
            )
    return 0
