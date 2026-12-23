"""Options of ``kt run``, the terminal doors, ``kt resume`` and ``kt attach``."""

import argparse
import math
from typing import Any

from kohakuterrarium.cli.select.args import add_attach_args, add_missing_images_arg

# Seconds ``kt run --task`` waits while only background jobs are running.
TASK_BACKGROUND_WAIT = math.inf


def _wait_seconds(text: str) -> float:
    """A number of seconds from 0 up, ``inf`` included."""
    seconds = float(text)
    if not seconds >= 0:
        raise argparse.ArgumentTypeError(f"{text} is not 0 or more seconds")
    return seconds


def add_run(subparsers: Any) -> None:
    """``kt run``."""
    run_parser = subparsers.add_parser("run", help="Run a creature")
    run_parser.add_argument(
        "agent_path",
        help="Path to creature config folder (e.g., creatures/swe)",
    )
    run_parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging level",
    )
    run_parser.add_argument(
        "--log-stderr",
        choices=["auto", "on", "off"],
        default="auto",
        help=(
            "Mirror logs to stderr. auto=on when I/O is not cli/tui "
            "(custom, package, stdout, plain), off=never, on=always"
        ),
    )
    session_group = run_parser.add_mutually_exclusive_group()
    session_group.add_argument(
        "--session",
        nargs="?",
        const="__auto__",
        default="__auto__",
        help="Session file path (default: auto in ~/.kohakuterrarium/sessions/). Use --no-session to disable.",
    )
    session_group.add_argument(
        "--no-session",
        action="store_true",
        help="Disable session persistence",
    )
    run_parser.add_argument(
        "--llm",
        default=None,
        help=(
            "Override LLM profile "
            "(e.g., codex/gpt-6-sol, gemini, anthropic/claude-sonnet-5.6)"
        ),
    )
    run_parser.add_argument(
        "--mode",
        choices=["cli", "plain", "tui", "ktui", "none"],
        default=None,
        help=(
            "Input/output mode. ``cli`` = rich inline prompt-toolkit "
            "Application, ``tui`` = full-screen Textual app, "
            "``ktui`` = the kohakutui front end (inline / hybrid / "
            "full screen, remembered in ktui.json), "
            "``plain`` = dumb stdout/stdin, ``none`` = headless: don't "
            "mount any user-facing IO shell, let the creature drive "
            "itself via its configured input/output modules (Discord "
            "bot, webhook listener, etc.). When omitted, the choice "
            "is auto-derived from the creature config's ``input.type`` "
            "— ``cli`` / ``tui`` get the matching shell, anything "
            "else (custom / package / none) runs headless. Without a "
            "terminal, the lines of standard input are the input and "
            "their end ends the run."
        ),
    )
    task_group = run_parser.add_mutually_exclusive_group()
    task_group.add_argument(
        "--task",
        default=None,
        help=(
            "Run the creature on this input and exit once its background jobs "
            "have reported back. The reply is printed to stdout, logs and "
            "notes to stderr. Exit code: 0 done, 1 the run failed, 124 timed "
            "out, 130 interrupted."
        ),
    )
    task_group.add_argument(
        "--task-file",
        default=None,
        metavar="PATH",
        help="Like --task, reading the input from PATH (``-`` = stdin).",
    )
    run_parser.add_argument(
        "--task-foreground",
        action="store_true",
        help=(
            "Run every tool and sub-agent call of the task in the foreground; "
            "the model is not offered background execution."
        ),
    )
    run_parser.add_argument(
        "--task-timeout",
        type=float,
        default=None,
        metavar="SECONDS",
        help="Give up on the task after this long (default: no limit).",
    )
    run_parser.add_argument(
        "--task-background-wait",
        type=_wait_seconds,
        default=TASK_BACKGROUND_WAIT,
        metavar="SECONDS",
        help=(
            "Give up when only background jobs have been running for this "
            "long (default: no limit; 0 = exit after the first turn)."
        ),
    )
    run_parser.add_argument(
        "--add",
        action="append",
        default=[],
        metavar="CONFIG",
        dest="add_creatures",
        help=(
            "Spawn an additional creature into the same graph at startup. "
            "Accepts a path or ``@pkg/creatures/<name>`` reference. May be "
            "repeated to assemble an ad-hoc team without writing a recipe. "
            "The added creatures are privileged, like the first."
        ),
    )
    run_parser.add_argument(
        "--channel",
        action="append",
        default=[],
        metavar="NAME",
        dest="add_channels",
        help=(
            "Create a shared channel and wire every creature in the graph "
            "as both listener and sender. May be repeated. Combined with "
            "``--add`` this lets you compose a multi-creature graph from "
            "the command line, e.g. ``kt run general --add critic "
            "--channel reviews``."
        ),
    )


def add_doors(subparsers: Any) -> None:
    """``kt ui|cli|tui``: their own parsers read the rest."""
    for name, about in (
        ("ui", "ktui: the launcher, or start / resume / attach (same as kt-ui)"),
        ("cli", "ktui inline or hybrid (same as kt-cli)"),
        ("tui", "ktui full screen (same as kt-tui)"),
    ):
        door = subparsers.add_parser(name, help=about, add_help=False)
        door.add_argument("argv", nargs=argparse.REMAINDER)


def add_resume(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "resume", help="Resume a session (by name, path, or list recent)"
    )
    parser.add_argument(
        "session",
        nargs="?",
        default=None,
        help="Session name/prefix, full path, or omit to list recent sessions",
    )
    parser.add_argument("--pwd", help="Override working directory")
    add_missing_images_arg(parser)
    parser.add_argument(
        "--last",
        action="store_true",
        help="Resume the most recent session",
    )
    parser.add_argument(
        "--mode",
        choices=["cli", "plain", "tui", "ktui"],
        default=None,
        help=(
            "Input/output surface. cli/plain=rich inline CLI, "
            "tui=full-screen Textual app, ktui=kohakutui front end. Omit for the default "
            "full-screen TUI. Without a terminal, plain or no mode reads the lines of "
            "standard input and ends after them."
        ),
    )
    parser.add_argument(
        "--llm",
        default=None,
        help=(
            "Override LLM profile "
            "(e.g., codex/gpt-6-sol, gemini, anthropic/claude-sonnet-5.6)"
        ),
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
    )
    parser.add_argument(
        "--log-stderr",
        choices=["auto", "on", "off"],
        default="auto",
        help=(
            "Mirror logs to stderr. auto=on when I/O is not cli/tui "
            "(custom, package, stdout, plain), off=never, on=always"
        ),
    )


def add_attach(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "attach",
        help="Open a session running in a KT server (kt serve / kt web) in ktui",
    )
    add_attach_args(parser)
    parser.add_argument(
        "--mode",
        choices=["inline", "hybrid", "fullscreen"],
        default=None,
        help="ktui renderer for this run (default: the remembered one)",
    )
