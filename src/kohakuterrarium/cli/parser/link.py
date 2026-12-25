"""Options of ``kt link``."""

import argparse

from kohakuterrarium.cli.parser.base import add_home_dir


def add_link_subparser(subparsers: argparse._SubParsersAction) -> None:
    about = "Connect Claude Code, Codex, agy and others"
    parser = subparsers.add_parser("link", help=about, description=about)
    parser.add_argument("--url", default="", help="the KT server to ask")
    add_home_dir(parser)
    commands = parser.add_subparsers(dest="link_command")
    add = commands.add_parser("add", help="Have KT start one as a creature of the team")
    add.add_argument(
        "program",
        nargs="?",
        default="",
        choices=("", "claude-code", "claude", "codex", "agy", "antigravity"),
        metavar="PROGRAM",
        help="claude-code, codex or agy; asked for when it is left out",
    )
    add.add_argument(
        "--model", default="", help="its model; `kt model list` shows them"
    )
    add.add_argument("--name", default="", help="how it is called in the team")
    add.add_argument(
        "--session",
        default="",
        help="id or name; needed when several are open, a new one starts when none is",
    )
    _add_place(add)
    invite = commands.add_parser("invite", help="Make a one-time invitation")
    invite.add_argument(
        "--privileged",
        action="store_true",
        help="the agent may change the whole group, like a creature you add",
    )
    invite.add_argument("--at", metavar="URL", help="address the agent reaches KT at")
    listing = commands.add_parser("list", help="Show who was invited")
    remove = commands.add_parser("remove", help="Take an agent out")
    remove.add_argument("guest", help="its name")
    for command in (invite, listing, remove):
        command.add_argument(
            "--session",
            default="",
            help="id or name; `invite` needs it when several are open",
        )
        command.add_argument(
            "--kt",
            action="store_true",
            help="agents that manage the whole KT, not one session",
        )
        _add_place(command)


def _add_place(command: argparse.ArgumentParser) -> None:
    """Which KT is meant; what stands before the command holds too."""
    command.add_argument(
        "--url", default=argparse.SUPPRESS, help="the KT server to ask"
    )
    add_home_dir(command)
