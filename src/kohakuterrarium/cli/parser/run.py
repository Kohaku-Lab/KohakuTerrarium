"""Options of ``kt run``, the terminal doors, ``kt resume`` and ``kt attach``."""

import argparse
from typing import Any

from kohakuterrarium.cli.parser.base import help_with
from kohakuterrarium.cli.parser.doors import (
    add_attach_args,
    add_all_parts_arg,
    add_here_arg,
    add_missing_images_arg,
)
from kohakuterrarium.cli.words import say
from kohakuterrarium.utils.config_dir import saved_sessions_dir


def _wait_seconds(text: str) -> float:
    """A number of seconds from 0 up, ``inf`` included."""
    seconds = float(text)
    if not seconds >= 0:
        wrong = "{text} is not a number of seconds from 0 up"
        raise argparse.ArgumentTypeError(say(wrong, text=text))
    return seconds


def add_task(parser: argparse.ArgumentParser) -> None:
    """The options of a task that ``kt run`` and ``kt resume`` share."""
    parser.add_argument(
        "--task",
        default=None,
        help=(
            "Run the creature on this input and exit once its background jobs "
            "have reported back. The reply is printed to stdout, logs and "
            "notes to stderr. Exit code: 0 done, 1 the run failed, 124 timed "
            "out, 130 interrupted. When the model's service does not answer the "
            "run fails; to have it wait instead: kt config provider outage "
            "NAME on."
        ),
    )
    parser.add_argument(
        "--task-file",
        default=None,
        metavar="PATH",
        help=(
            "Like --task, reading the input from PATH (``-`` = stdin). "
            "With --task, the text follows its words."
        ),
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help=(
            "Print the answer of the task as JSON: with its exit code, error, "
            "session, model, questions, tools, tokens and seconds."
        ),
    )
    parser.add_argument(
        "--task-timeout",
        type=float,
        default=None,
        metavar="SECONDS",
        help="Give up on the task after this long (default: no limit).",
    )
    parser.add_argument(
        "--task-background-wait",
        type=_wait_seconds,
        default=None,
        metavar="SECONDS",
        help=(
            "Give up when only background jobs have been running for this "
            "long (0 = exit after the first turn, inf = no limit). Default: "
            "wait for all of them but servers without any work."
        ),
    )


def add_run(subparsers: Any) -> None:
    """``kt run``."""
    run_parser = subparsers.add_parser("run", help="Run a creature")
    run_parser.add_argument(
        "agent_path",
        help="A creature folder, a recipe folder, or @package/creatures/name",
    )
    run_parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default=None,
        help="How much goes into the log",
    )
    run_parser.add_argument(
        "--log-stderr",
        choices=["auto", "on", "off"],
        default="auto",
        help=(
            "Print the log in the terminal too. auto: with --log-level, "
            "unless ktui owns the terminal"
        ),
    )
    session_group = run_parser.add_mutually_exclusive_group()
    to_file = session_group.add_argument(
        "--session",
        nargs="?",
        const="__auto__",
        default="__auto__",
    )
    help_with(
        to_file,
        "Save the session in this file (default: a new one in %(folder)s)",
        folder=saved_sessions_dir(),
    )
    session_group.add_argument(
        "--no-session",
        action="store_true",
        help="Do not save the session",
    )
    run_parser.add_argument(
        "--llm",
        default=None,
        help=(
            "The model to use, for example codex/gpt-6.2-sol, gemini or "
            "anthropic/claude-sonnet-5.6"
        ),
    )
    run_parser.add_argument(
        "--mode",
        choices=["cli", "plain", "tui", "ktui", "none"],
        default=None,
        help=(
            "Where you talk to it. ktui: inline, hybrid or full screen, as "
            "it was last; cli: inline; tui: full screen; plain: standard "
            "input and output; none: nowhere, only its own input and output "
            "modules run. Without this option the config of the creature "
            "decides. Without a terminal, the lines of standard input are "
            "the input and their end ends the run."
        ),
    )
    add_task(run_parser)
    run_parser.add_argument(
        "--task-foreground",
        action="store_true",
        help=(
            "Run every tool and sub-agent call of the task in the foreground; "
            "the model is not offered background execution."
        ),
    )
    run_parser.add_argument(
        "--add",
        action="append",
        default=[],
        metavar="CONFIG",
        dest="add_creatures",
        help=(
            "Start one more creature in the same session, like the first one. "
            "May be repeated."
        ),
    )
    run_parser.add_argument(
        "--channel",
        action="append",
        default=[],
        metavar="NAME",
        dest="add_channels",
        help=(
            "Make a channel in which all creatures of the session read and "
            "write. May be repeated."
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
        "resume", help="Resume a session (by title, name or path, or list recent)"
    )
    parser.add_argument(
        "session",
        nargs="?",
        default=None,
        help="Title, name or path of the session; without it the recent ones are listed",
    )
    parser.add_argument("--pwd", help="Work in this folder instead of the one it had")
    add_here_arg(parser)
    add_missing_images_arg(parser)
    add_all_parts_arg(parser)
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
            "Where you talk to it. ktui: as it was last; cli and plain: inline; "
            "tui: full screen. Without a terminal, plain or no mode reads the "
            "lines of standard input and ends after them."
        ),
    )
    parser.add_argument(
        "--llm",
        default=None,
        help=(
            "The model to use, for example codex/gpt-6.2-sol, gemini or "
            "anthropic/claude-sonnet-5.6"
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
            "Print the log in the terminal too. auto: only when ktui does "
            "not own the terminal"
        ),
    )
    add_task(parser)


def add_attach(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "attach",
        help="Open a session running in a KT server (kt serve / kt web) in ktui",
    )
    add_attach_args(parser)
    parser.add_argument(
        "--forget",
        action="store_true",
        help="Forget the sign-in kept on this computer for the server at --url",
    )
    parser.add_argument(
        "--mode",
        choices=["inline", "hybrid", "fullscreen"],
        default=None,
        help="How ktui is drawn this once (default: as it was last)",
    )
