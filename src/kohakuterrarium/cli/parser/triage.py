"""Options of ``kt triage``."""

from typing import Any

from kohakuterrarium.cli.parser.base import add_home_dir

_AGENTS = ("claude", "codex", "antigravity")


def add_triage_subparser(subparsers: Any) -> None:
    """Register the ``triage`` subcommand on the main parser."""
    parser = subparsers.add_parser(
        "triage",
        help="Investigate a problem on this machine with a coding agent",
        description=(
            "Write machine context and the triage playbook, then start Claude Code, "
            "Codex, or Antigravity to diagnose the problem and help file an issue."
        ),
    )
    parser.add_argument(
        "--agent",
        choices=_AGENTS,
        default=None,
        help="Agent CLI to use (default: ask when multiple are installed)",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Model passed through to the agent CLI (default: the agent's default)",
    )
    add_home_dir(parser)


__all__ = ["add_triage_subparser"]
