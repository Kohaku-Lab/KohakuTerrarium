"""Interactive and scriptable setup for a workspace's standalone MCP server."""

import json
import sys
from pathlib import Path

from kohakuterrarium.cli.parser.mcp import MODE_NAMES
from kohakuterrarium.cli.words import say
from kohakuterrarium.cli.words.layout import facts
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
_CLIENT = "tunnel-client"
_SHOWN = {saved: shown for shown, saved in MODE_NAMES.items()}


def _choose_way(current: str) -> str:
    """Ask for a way by number or name; returns the name it is saved under."""
    print(say("How should ChatGPT or another client reach this computer?"))
    for number, (name, needs) in enumerate(_WAYS, 1):
        print(f"  {number}  {say(needs)} ({name})")
    answer = _prompt(say("Way, by number or name"), _SHOWN[current])
    if answer.isdecimal() and 1 <= int(answer) <= len(_WAYS):
        answer = _WAYS[int(answer) - 1][0]
    try:
        return MODE_NAMES[_SHOWN.get(answer, answer)]
    except KeyError:
        names = ", ".join(name for name, _ in _WAYS)
        raise ValueError(say("The way is one of: {names}", names=names)) from None


def _prompt(label, current=""):
    answer = input(f"{label} [{current}]: ").strip()
    return answer or current


def _path_prompt(label, current):
    keeps = say("{label} (Enter keeps it, - takes the default)", label=label)
    answer = _prompt(keeps, current or "")
    return (None, True) if answer == "-" else (Path(answer) if answer else None, False)


def _wizard(store, original, options):
    defaults = original.summary() if original else {}
    print(f"{say('settings in')}: {store.process_directory}")
    mode = _choose_way(
        options["tunnel"] or defaults.get("tunnel") or MODE_NAMES[_WAYS[0][0]]
    )
    options["tunnel"] = mode
    if mode not in NO_ORIGIN:
        options["public_origin"] = (
            _prompt(
                say("Public HTTPS address"),
                options["public_origin"] or defaults.get("public_origin") or "",
            )
            or None
        )
    options["port"] = int(
        _prompt(
            say("Port on this computer"),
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
        say("File with the MCP settings"),
        "-" if options["clear_tools_config"] else path,
    )
    if mode == "ngrok":
        options["ngrok_bin"] = _prompt(
            say("The program {name}", name="ngrok"),
            options["ngrok_bin"] or defaults.get("ngrok_bin", "ngrok"),
        )
        path = options["ngrok_config"] or (
            None if options["clear_ngrok_config"] else defaults.get("ngrok_config")
        )
        options["ngrok_config"], options["clear_ngrok_config"] = _path_prompt(
            say("Settings file of ngrok"),
            "-" if options["clear_ngrok_config"] else path,
        )
    if mode == "cloudflare":
        options["cloudflared_bin"] = _prompt(
            say("The program {name}", name="cloudflared"),
            options["cloudflared_bin"]
            or defaults.get("cloudflared_bin", "cloudflared"),
        )
        options["cloudflare_tunnel_id"] = (
            _prompt(
                say("ID of the Cloudflare tunnel (UUID)"),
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
            _prompt(say("File with the credentials of the tunnel"), credentials) or None
        )
    if mode == "openai":
        for name, label, fallback in (
            ("tunnel_client_bin", say("The program {name}", name=_CLIENT), _CLIENT),
            ("openai_tunnel_id", say("ID of the OpenAI tunnel"), ""),
            ("openai_key_file", say("File with the OpenAI key"), ""),
        ):
            saved = options[name] or defaults.get(name) or fallback
            options[name] = _prompt(label, saved) or None
    return options


def way_in(settings: dict) -> str:
    """One way in with the address or tunnel it leads through."""
    name = _SHOWN[settings["tunnel"]]
    if settings["tunnel"] == "openai":
        tunnel = settings["openai_tunnel_id"]
        return say("{way}; tunnel: {tunnel}", way=name, tunnel=tunnel)
    address = settings["public_origin"] or say("a new one at every start")
    return say("{way}; address: {address}", way=name, address=address)


def _new_connection(candidate) -> str:
    """What changes for the client when the way in is another one."""
    if candidate.public_origin:
        return say(
            "The public address changed: update the connection URL in ChatGPT after the "
            "restart."
        )
    if candidate.tunnel == "cloudflare_quick":
        return say("Every start gives a new connection URL: replace it in ChatGPT.")
    return say(
        "There is no connection URL any more: after the restart, choose the tunnel in "
        "ChatGPT."
    )


def _change(before, after) -> str:
    """``before -> after``, or the new value alone when there was none."""
    shown = say("none") if after is None else str(after)
    return shown if before is None else f"{before} -> {shown}"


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
            saves = "These settings are saved. The server is not started yet:"
            print(f"\n{say(saves)}")
            changes = (
                (key, _change(previous.get(key), value))
                for key, value in candidate.summary().items()
                if previous.get(key) != value
            )
            print("\n".join(facts(changes)))
            if previous and previous["public_origin"] != candidate.public_origin:
                print(_new_connection(candidate))
            if previous:
                print(
                    say(
                        "A server that runs keeps its settings until it is stopped and "
                        "started again."
                    )
                )
            if input(say("Save them? [y/N]: ")).strip().lower() not in {"y", "yes"}:
                print(say("Cancelled. Nothing was saved."))
                return 0
    except (EOFError, KeyboardInterrupt):
        print(f"\n{say('Cancelled. Nothing was saved.')}")
        return 1
    # Cancellation of input is safe to describe as unsaved. Once committing,
    # interruption may occur after the atomic replace has already succeeded.
    result = session.save(candidate)
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(say("Saved in {folder}.", folder=store.process_directory))
        way = way_in(candidate.summary())
        print(f"  {say('{way}; port: {port}', way=way, port=candidate.port)}")
        if result["origin_changed"]:
            print(_new_connection(candidate))
        if result["restart_required"]:
            again = "To use the new settings: {command}"
            print(say(again, command="kt mcp-serve restart"))
        elif result["running"]:
            print(say("The server that runs goes on as before."))
        else:
            begin = (
                "Start it, then choose the tunnel in ChatGPT: {command}"
                if candidate.tunnel == "openai"
                else "Start it, then give its private URL to ChatGPT: {command}"
            )
            print(say(begin, command="kt mcp-serve start"))
    return 0
