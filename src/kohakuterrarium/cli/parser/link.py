"""Options of ``kt link``."""

import argparse

from kohakuterrarium.cli.parser.base import add_home_dir


def add_link_subparser(subparsers: argparse._SubParsersAction) -> None:
    about = "Invite an agent outside KT (Claude Code, Codex, ...) into a session"
    parser = subparsers.add_parser("link", help=about, description=about)
    commands = parser.add_subparsers(dest="link_command", required=True)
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
        command.add_argument("--url", default="", help="the KT server to ask")
        add_home_dir(command)
