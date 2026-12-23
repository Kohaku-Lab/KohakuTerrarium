"""KohakuTerrarium command-line entry point."""

import argparse
import sys

from kohakuterrarium.utils.fd_limit import raise_fd_limit
from kohakuterrarium.utils.interpreter import executable_is_stub
from kohakuterrarium.utils.logging import configure_utf8_stdio
from kohakuterrarium.utils.startup_trace import mark as mark_startup


def _build_parser():
    from kohakuterrarium.cli._main import _build_parser as build_parser

    return build_parser()


def _version_requested(argv: list[str]) -> bool:
    return "--version" in argv and all(
        arg in {"--version", "--verbose"} for arg in argv
    )


# ``kt ui|cli|tui``: the same front doors as ``kt-ui`` / ``kt-cli`` / ``kt-tui``
TERMINAL_DOORS = ("ui", "cli", "tui")
# ``kt link`` with any other word is the ``kt-link`` command.
LINK_USER_COMMANDS = ("invite", "list", "remove", "-h", "--help")


def _terminal_door(name: str, argv: list[str]) -> int:
    if name == "cli":
        from kohakuterrarium.cli.entry.cli import main as door

        return door(argv)
    if name == "tui":
        from kohakuterrarium.cli.entry.tui import main as door

        return door(argv)
    from kohakuterrarium.cli.entry.ui import main as ui

    return ui(argv)


def _build_surface_parser(command: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"kt {command}")
    if command == "web":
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
    elif command == "app":
        parser.add_argument(
            "--port", type=int, default=8001, help="Internal server port"
        )
        parser.add_argument(
            "--log-level",
            choices=["DEBUG", "INFO", "WARNING", "ERROR"],
            default="INFO",
            help="Logging level",
        )
    return parser


def _dispatch_surface(command: str, args: argparse.Namespace) -> int:
    mark_startup("dispatch_selected", surface=command, command=command)
    if command == "web":
        from kohakuterrarium.serving.web import run_web_server

        run_web_server(
            host=args.host,
            port=args.port,
            dev=args.dev,
            log_level=args.log_level,
        )
    else:
        from kohakuterrarium.serving.desktop.desktop import launch_desktop_app

        launch_desktop_app(port=args.port, log_level=args.log_level)
    return 0


def _opened_as_app() -> bool:
    """Whether the packaged application was opened by its icon, not in a terminal."""
    return executable_is_stub() and not (sys.stdin and sys.stdin.isatty())


def main() -> int:
    configure_utf8_stdio(log=False)
    raise_fd_limit()
    argv = sys.argv[1:]
    if _version_requested(argv):
        from kohakuterrarium.cli.version import format_version_report

        mark_startup("parser_ready", surface="cli")
        mark_startup("dispatch_selected", surface="cli", command="version")
        print(format_version_report(verbose="--verbose" in argv))
        return 0
    if not argv and _opened_as_app():
        argv = ["app"]
    if not argv:
        from kohakuterrarium.cli.entry.start import main as start_cli

        mark_startup("dispatch_selected", surface="ktui", command="start")
        return start_cli(lambda: _build_parser().print_help())
    if argv[0] in TERMINAL_DOORS:
        # the terminal front doors parse the rest themselves (their --help included)
        mark_startup("dispatch_selected", surface=argv[0], command=argv[0])
        return _terminal_door(argv[0], argv[1:])
    if argv[0] == "link" and argv[1:] and argv[1] not in LINK_USER_COMMANDS:
        from kohakuterrarium.link.client import main as guest_side

        return guest_side(argv[1:])
    if argv[0] in {"web", "app"}:
        command = argv[0]
        args = _build_surface_parser(command).parse_args(argv[1:])
        mark_startup("parser_ready", surface=command)
        return _dispatch_surface(command, args)
    from kohakuterrarium.cli._main import main as cli_main

    return cli_main()


__all__ = ["main"]
