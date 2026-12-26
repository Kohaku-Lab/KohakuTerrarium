"""Shared argument surface for the cli/tui front doors.

``kt cli`` / ``kt tui`` and the standalone commands ``kt-cli`` /
``kt-tui`` all expose the same subset of ``kt run``
options, minus ``--mode`` (the command name fixes the mode) and with an
*optional* creature argument (omitted → startup picker).

:func:`add_run_like_args` is the single definition both paths build on so
they can never drift; :func:`parse_standalone_args` wraps it in a
top-level ``argparse.ArgumentParser`` for the standalone entry modules.

A leading ``resume`` verb (``kt cli resume <query>``) switches to the
resume argument surface — the ``--mode`` is again fixed by the command
name, so :func:`add_resume_like_args` mirrors ``kt resume`` minus that
flag.
"""

import argparse
import sys

from kohakuterrarium.cli.parser.base import Parser, add_place_args, help_with
from kohakuterrarium.utils.config_dir import saved_sessions_dir

_LOG_LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR"]


def add_run_like_args(parser: argparse.ArgumentParser) -> None:
    """Register the run-like options shared by cli/tui front doors."""
    parser.add_argument(
        "agent_path",
        nargs="?",
        default=None,
        help=(
            "A creature folder, a recipe folder, or @package/creatures/name; "
            "without it you choose from a list"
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
    add_place_args(parser)
    session_group = parser.add_mutually_exclusive_group()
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
    parser.add_argument(
        "--log-level",
        choices=_LOG_LEVELS,
        default="INFO",
        help="How much goes into the log",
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
    parser.add_argument(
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
    parser.add_argument(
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


def add_missing_images_arg(parser: argparse.ArgumentParser) -> None:
    """Register the non-interactive resume image policy."""
    parser.add_argument(
        "--missing-images",
        choices=("ignore", "warn", "error"),
        help="What to do when pictures of the conversation are gone, without asking",
    )


def add_here_arg(parser: argparse.ArgumentParser) -> None:
    """Register going on here with a session that a worker has."""
    parser.add_argument(
        "--here",
        action="store_true",
        help=(
            "Go on on this computer with a session that another machine has "
            "(default: it goes on there, through the running KT)"
        ),
    )


def add_all_parts_arg(parser: argparse.ArgumentParser) -> None:
    """Register using all that the file of a session from elsewhere names."""
    parser.add_argument(
        "--all-parts",
        action="store_true",
        help=(
            "Also use what only the file of a session from elsewhere names: "
            "programs, code, addresses and folders; from then on it is used"
        ),
    )


def add_resume_like_args(parser: argparse.ArgumentParser) -> None:
    """Register the resume options shared by the cli/tui front doors.

    Mirrors ``kt resume`` minus ``--mode`` (the command name fixes it).
    """
    parser.add_argument(
        "query",
        nargs="?",
        default=None,
        help="Title, name or path of the session; without it the recent ones are listed",
    )
    parser.add_argument(
        "--pwd", default=None, help="Work in this folder instead of the one it had"
    )
    add_here_arg(parser)
    add_missing_images_arg(parser)
    add_all_parts_arg(parser)
    parser.add_argument(
        "--last",
        action="store_true",
        help="Resume the most recent session",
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
        choices=_LOG_LEVELS,
        default="INFO",
        help="How much goes into the log",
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


def add_attach_args(parser: argparse.ArgumentParser) -> None:
    """``kt attach`` / ``kt ui attach``: a session running in a KT server."""
    parser.add_argument(
        "session",
        nargs="?",
        default=None,
        help="Name or id of the running session; without it you choose",
    )
    parser.add_argument(
        "--url",
        default=None,
        help="Address of the KT server (default: the one of kt serve)",
    )
    parser.add_argument("--creature", default=None, help="Show this creature first")


def parse_standalone_args(
    prog: str, argv: list[str] | None = None
) -> argparse.Namespace:
    """Build + parse args for ``kt cli`` / ``kt tui`` without kohakutui.

    A leading ``resume`` verb selects the resume surface; the returned
    namespace carries ``resume=True`` and the resume args. Otherwise the
    run-like surface applies and ``resume=False``.
    """
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "resume":
        parser = Parser(
            prog=f"{prog} resume",
            description="Go on with a saved session.",
        )
        add_resume_like_args(parser)
        ns = parser.parse_args(argv[1:])
        ns.resume = True
        return ns
    parser = Parser(
        prog=prog,
        description=(
            "Talk to a creature in the terminal. Without one you choose from a "
            "list; `resume` goes on with a saved session."
        ),
    )
    add_run_like_args(parser)
    ns = parser.parse_args(argv)
    ns.resume = False
    return ns
