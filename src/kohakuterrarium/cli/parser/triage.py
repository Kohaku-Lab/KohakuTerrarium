"""Options of ``kt triage``."""

from typing import Any

from kohakuterrarium.cli.parser.base import add_home_dir
from kohakuterrarium.hosting.triage.options import add_options


def add_triage_subparser(subparsers: Any) -> None:
    """Add ``kt triage`` to the parser."""
    parser = subparsers.add_parser(
        "triage",
        help="Find out with a coding agent what is wrong with this KT",
        description=(
            "Write down what this KT is and how it is installed, and start Claude Code, "
            "Codex or Antigravity with it to find the fault and, if you want, report it."
        ),
    )
    add_options(parser)
    add_home_dir(parser)


__all__ = ["add_triage_subparser"]
