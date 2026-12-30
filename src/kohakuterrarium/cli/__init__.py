"""KohakuTerrarium command-line entry point."""

import argparse
import os
import sys
from collections.abc import Callable
from functools import partial

from kohakuterrarium.cli.asking import NobodyToAsk
from kohakuterrarium.cli.commands import COMMANDS, build_parser
from kohakuterrarium.cli.first_use import note_first_use
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.errors import KTError
from kohakuterrarium.launcher.outside.trust import trust_as_the_system_does
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.computer import computer_refusal
from kohakuterrarium.utils.logging import configure_utf8_stdio, get_logger
from kohakuterrarium.utils.moved import note_place
from kohakuterrarium.utils.network.on_demand import start_servers_with
from kohakuterrarium.utils.platform.math_threads import import_numpy
from kohakuterrarium.utils.process.interpreter import executable_is_stub
from kohakuterrarium.utils.process.limits import lift_process_limits
from kohakuterrarium.utils.process.startup_trace import mark as mark_startup

logger = get_logger(__name__)

# ``kt ui|cli|tui``: the front doors in a terminal, also ``kt-ui`` / ``kt-cli`` / ``kt-tui``
TERMINAL_DOORS = ("ui", "cli", "tui")
# ``kt link`` with any other word is the ``kt-link`` command.
LINK_USER_COMMANDS = (
    "add",
    "invite",
    "list",
    "remove",
    "--url",
    "--home-dir",
    "-h",
    "--help",
)
# Names a command had before, which still work.
FORMER_NAMES = {"gem": "gems"}
# Commands whose questions may meet Ctrl-C or a closed standard input.
PROMPTING_COMMANDS = frozenset(
    {"admin", "config", "history", "login", "memory", "service"}
)

# Commands that run creatures or look at the models and modules of packages
USES_PACKAGES = frozenset({"run", "resume", "model", *TERMINAL_DOORS})

# Commands that run creatures themselves; ``kt resume`` first looks for its session.
RUNS_CREATURES = frozenset({"run", *TERMINAL_DOORS})

# Commands that work in the folder of ``--home-dir``. Others look for a server with it.
WORKS_IN_HOME_DIR = frozenset({"admin", "config", "doctor", "login", "setup", "triage"})

ready_libraries = deferred("kohakuterrarium.cli.install.libraries:ready_libraries")
format_version_report = deferred(
    "kohakuterrarium.cli.install.told:format_version_report"
)
start_cli = deferred("kohakuterrarium.cli.entry.start:main")
guest_side = deferred("kohakuterrarium.link.client:main")
start_servers_with(deferred("kohakuterrarium.cli.serve.on_demand:ensure_server"))


def _opened_as_app() -> bool:
    """Whether the packaged application was opened by its icon, not in a terminal."""
    return executable_is_stub() and not is_terminal(sys.stdin)


def _show_version(verbose: bool) -> int:
    mark_startup("dispatch_selected", surface="cli", command="version")
    print(format_version_report(verbose=verbose))
    return 0


def _start() -> int:
    """``kt`` alone."""
    trust_as_the_system_does()
    note_first_use()
    mark_startup("dispatch_selected", surface="ktui", command="start")
    import_numpy()
    ready_libraries()
    return _told(lambda: start_cli(lambda: build_parser().print_help()))


def _told(command: Callable[[], int]) -> int:
    """Run ``command``; what KT or this computer refuses is said in a sentence."""
    try:
        return command()
    except (KTError, OSError) as exc:
        if not isinstance(exc, KTError) and computer_refusal(exc) is None:
            raise
        logger.warning("the command failed", error=str(exc), exc_info=True)
        print(say("Error: {error}", error=reason(exc)), file=sys.stderr)
        return 2 if isinstance(exc, NobodyToAsk) else 1


def _run(args: argparse.Namespace) -> int:
    """Run the command that ``args`` names."""
    trust_as_the_system_does()
    mark_startup("dispatch_selected", surface=args.command, command=args.command)
    if args.command in WORKS_IN_HOME_DIR and (home := getattr(args, "home_dir", "")):
        os.environ["KT_CONFIG_DIR"] = home
    try:
        return _told(partial(_run_ready, args))
    except (EOFError, KeyboardInterrupt):
        if args.command not in PROMPTING_COMMANDS:
            raise
        print(say("\nCancelled: no answer was given."), file=sys.stderr)
        return 1


def _run_ready(args: argparse.Namespace) -> int:
    if args.command not in ("uninstall", "triage"):
        note_first_use()
    if args.command != "triage":
        note_place()
    if args.command in RUNS_CREATURES:
        import_numpy()
    if args.command in USES_PACKAGES:
        ready_libraries()
    return COMMANDS[args.command](args)


def main() -> int:
    configure_utf8_stdio(log=False)
    lift_process_limits()
    argv = sys.argv[1:]
    if not argv and _opened_as_app():
        argv = ["app"]
    if not argv:
        return _start()
    argv[0] = FORMER_NAMES.get(argv[0], argv[0])
    if argv[0] in TERMINAL_DOORS:
        # the terminal front doors parse the rest themselves (their --help included)
        return _run(argparse.Namespace(command=argv[0], argv=argv[1:]))
    if argv[0] == "link" and argv[1:] and argv[1] not in LINK_USER_COMMANDS:
        trust_as_the_system_does()
        return guest_side(argv[1:])
    args = build_parser(argv[0]).parse_args(argv)
    mark_startup("parser_ready", surface="cli")
    if args.version:
        return _show_version(args.verbose)
    if args.command is None:
        return _start()
    return _run(args)


__all__ = ["main"]
