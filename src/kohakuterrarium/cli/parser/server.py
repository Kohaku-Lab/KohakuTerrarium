"""Options of the commands that start or manage a KT server."""

import argparse
from typing import Any

DEFAULT_WAY = "home"
WAYS = ("home", "cloudflare-quick", "cloudflare-fixed", "ngrok")


def add_serve_subparser(subparsers) -> None:
    """Register web-server lifecycle commands."""
    serve_parser = subparsers.add_parser("serve", help="Manage the web UI daemon")
    serve_parser.set_defaults(
        serve_command="start",
        host="127.0.0.1",
        port=8001,
        dev=False,
        log_level="INFO",
    )
    serve_sub = serve_parser.add_subparsers(dest="serve_command")

    start_parser = serve_sub.add_parser("start", help="Start the web daemon")
    _add_start_options(start_parser)
    start_parser.add_argument("--dev", action="store_true")
    start_parser.add_argument(
        "--lab-token",
        default="",
        help="lab-host: token workers must present (default: one the host makes and shows)",
    )
    start_parser.add_argument(
        "-f",
        "--foreground",
        action="store_true",
        help="Run inline instead of spawning a daemon (Ctrl+C to stop)",
    )

    stop_parser = serve_sub.add_parser("stop", help="Stop the web daemon")
    stop_parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="Seconds it may take to save its sessions before it is ended (default 30)",
    )

    restart_parser = serve_sub.add_parser("restart", help="Restart the web daemon")
    restart_parser.add_argument("--host", default="127.0.0.1")
    restart_parser.add_argument("--port", type=int, default=8001)
    restart_parser.add_argument("--dev", action="store_true")
    restart_parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
    )
    restart_parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="Seconds it may take to save its sessions before it is ended (default 30)",
    )
    restart_parser.add_argument(
        "--mode", choices=["standalone", "lab-host"], default="standalone"
    )
    restart_parser.add_argument("--lab-bind", default="")
    restart_parser.add_argument("--lab-token", default="")
    restart_parser.add_argument("--home-dir", default="")
    restart_parser.add_argument("-f", "--foreground", action="store_true")
    restart_parser.add_argument("--no-resume", action="store_true")

    serve_sub.add_parser("status", help="Show daemon status")
    at_login = serve_sub.add_parser(
        "at-login", help="Start the web daemon whenever you log in (off by default)"
    )
    at_login.add_argument(
        "at_login_action",
        nargs="?",
        choices=("on", "off", "status"),
        default="status",
        help="on, with the options it starts with; off; or how it stands (default)",
    )
    _add_start_options(at_login)
    add_tunnel_subparser(serve_sub)

    logs_parser = serve_sub.add_parser("logs", help="Show daemon logs")
    logs_parser.add_argument("--follow", action="store_true")
    logs_parser.add_argument("--lines", type=int, default=80)


def _add_start_options(parser: Any) -> None:
    """How a background server starts, now or at the login."""
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
    )
    parser.add_argument(
        "--mode",
        choices=["standalone", "lab-host"],
        default="standalone",
        help="standalone (default) or lab-host (multi-node controller)",
    )
    parser.add_argument(
        "--lab-bind",
        default="",
        help="lab-host: host:port to bind the Lab WebSocket transport (default 127.0.0.1:8100)",
    )
    parser.add_argument(
        "--home-dir",
        default="",
        help=(
            "config home (api keys, OAuth tokens, profiles, MCP servers, "
            "sessions). Sets KT_CONFIG_DIR. Default: ~/.kohakuterrarium."
        ),
    )
    parser.add_argument(
        "--no-resume",
        action="store_true",
        help="Do not restore the sessions that were running when the server last stopped",
    )


def add_tunnel_subparser(serve_sub: Any) -> None:
    """Register ``kt serve tunnel`` and its actions."""
    parser = serve_sub.add_parser(
        "tunnel", help="Use this computer's KT from a phone (pair with a QR code)"
    )
    parser.set_defaults(tunnel_action="open")
    parser.add_argument(
        "--way",
        choices=WAYS,
        default=DEFAULT_WAY,
        help="home: the home network; cloudflare-quick: a temporary address on the "
        "internet through Cloudflare (experimental); cloudflare-fixed: a name of your "
        "own domain at Cloudflare; ngrok: the address of your ngrok account",
    )
    parser.add_argument("--home-dir", default="", help="config home of the server")
    actions = parser.add_subparsers(dest="tunnel_action")
    actions.add_parser("status", help="Show the address and the paired devices")
    actions.add_parser("close", help="Close it; no other device gets in")
    forget = actions.add_parser("forget", help="Set a fixed address up again")
    forget.add_argument(
        "forgotten_way", metavar="way", choices=("cloudflare-fixed", "ngrok")
    )
    page = actions.add_parser(
        "page", help="Let a page of another website use this KT, with a code"
    )
    page.add_argument(
        "page",
        nargs="?",
        default="",
        help="its address, for example https://kt.example.com: adds a link and QR code",
    )
    actions.add_parser(
        "allow-public", help="Let your own tunnel or proxy reach KT without a login"
    )
    actions.add_parser("refuse-public", help="Undo allow-public")
    remove = actions.add_parser("remove", help="Remove a paired device")
    remove.add_argument("device", help="its id, as shown by status")


def add_web(subparsers: Any) -> None:
    parser = subparsers.add_parser("web", help="Serve web UI + API (single process)")
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host (default: 127.0.0.1, use 0.0.0.0 for LAN)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8001,
        help="Bind port (auto-increments if busy)",
    )
    parser.add_argument(
        "--dev",
        action="store_true",
        help="API-only mode (run vite dev server separately)",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging level",
    )


def add_app(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "app", help="Launch native desktop UI (requires pywebview)"
    )
    parser.add_argument(
        "--quit",
        action="store_true",
        help="End a KT that goes on without a window because a Gem lives in it",
    )
    parser.add_argument("--port", type=int, default=8001, help="Internal server port")
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging level",
    )


def add_run_server(subparsers: Any) -> None:
    """``kt __run-server``: the process behind ``kt serve start``."""
    parser = subparsers.add_parser("__run-server", help=argparse.SUPPRESS)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--dev", action="store_true")
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
    )
    parser.add_argument("--state-path", default=None)
    parser.add_argument(
        "--mode",
        choices=["standalone", "lab-host"],
        default="standalone",
    )
    parser.add_argument("--lab-bind", default=None)
    parser.add_argument("--lab-token", default=None)
    parser.add_argument("--idle-exit", type=float, default=None)


def add_run_at_login(subparsers: Any) -> None:
    """``kt __serve-at-login``: what the system starts at the login."""
    parser = subparsers.add_parser("__serve-at-login", help=argparse.SUPPRESS)
    _add_start_options(parser)
    parser.set_defaults(dev=False)
