"""Options of ``kt admin``."""

import argparse

from kohakuterrarium.cli.parser.base import add_home_dir
from kohakuterrarium.cli.parser.numbers import from_one

_ROLE = (
    "What the person may be: user, or admin who also runs the server (default: user)"
)


def add_admin_subparser(subparsers: argparse._SubParsersAction) -> None:
    """Mount the ``kt admin`` parser tree."""
    admin = subparsers.add_parser(
        "admin",
        help="Secrets, accounts and invitations of a server: for who runs it",
    )
    admin_sub = admin.add_subparsers(dest="admin_command", required=False)

    admin_sub.add_parser(
        "set-host-token",
        help="Make a new host_token and save it in config.toml",
    )
    admin_sub.add_parser(
        "set-admin-token",
        help="Make a new admin_token and save it in config.toml",
    )
    show = admin_sub.add_parser(
        "show-host-token",
        help="Print the host_token",
    )
    show.add_argument("--yes", action="store_true", help=argparse.SUPPRESS)
    admin_sub.add_parser(
        "rotate-host-token",
        help="Make a new host_token; every device has to connect again with it",
    )

    qr = admin_sub.add_parser(
        "show-host-qr",
        help="Show a QR code that a phone scans to connect to this server",
    )
    qr.add_argument(
        "--url",
        default="",
        help=(
            "Address of this server as the phone reaches it, for example "
            "https://kt.home.lan:8001. Without it: http://<address in your "
            "network>:8001, which can be the wrong one on a computer with "
            "several networks"
        ),
    )
    qr.add_argument("--yes", action="store_true", help=argparse.SUPPRESS)

    users = admin_sub.add_parser("users", help="The accounts")
    users_sub = users.add_subparsers(dest="users_command", required=True)
    add_user = users_sub.add_parser("add", help="Make an account")
    add_user.add_argument("username")
    add_user.add_argument(
        "--role",
        choices=["user", "admin"],
        default="user",
        help=_ROLE,
    )
    _add_kind_arguments(add_user)
    users_sub.add_parser("list", help="List the accounts")
    grant = users_sub.add_parser("grant", help="Make somebody an admin")
    grant.add_argument("username")
    demote = users_sub.add_parser("demote", help="Make an admin an ordinary user again")
    demote.add_argument("username")
    trust = users_sub.add_parser(
        "trust",
        help=(
            "Everything works for the account: commands, terminal, all folders. "
            "In effect it can read everything on this machine"
        ),
    )
    trust.add_argument("username")
    limit = users_sub.add_parser(
        "limit",
        help=(
            "The account gets its own work folder and the folders named here, and "
            "no commands. Its running creatures stop"
        ),
    )
    limit.add_argument("username")
    _add_folder_argument(limit)
    give = users_sub.add_parser(
        "give",
        help=(
            "Give an account a copy of a session of this computer; the files of its "
            "working folder and your keys do not come along"
        ),
    )
    give.add_argument("username")
    give.add_argument("session", help="File, name or title of the session")
    disable = users_sub.add_parser(
        "disable", help="Turn an account off and sign it out everywhere"
    )
    disable.add_argument("username")
    enable = users_sub.add_parser("enable", help="Turn an account on again")
    enable.add_argument("username")
    reset = users_sub.add_parser(
        "reset-password", help="Set a new password and sign the account out everywhere"
    )
    reset.add_argument("username")
    delete = users_sub.add_parser(
        "delete", help="Delete an account; its folder with the sessions stays"
    )
    delete.add_argument("username")
    delete.add_argument(
        "--yes",
        action="store_true",
        help="Do not ask first",
    )

    invitations = admin_sub.add_parser(
        "invitations", help="Invitations: each one is good for making one account"
    )
    inv_sub = invitations.add_subparsers(dest="inv_command", required=True)
    create = inv_sub.add_parser("create", help="Make an invitation")
    create.add_argument(
        "--role",
        choices=["user", "admin"],
        default="user",
        help=_ROLE,
    )
    _add_kind_arguments(create)
    create.add_argument(
        "--expires-in-hours",
        type=from_one,
        default=None,
        help="How many hours it is valid (default: until it is used)",
    )
    inv_sub.add_parser("list", help="List the invitations nobody used yet")
    revoke = inv_sub.add_parser(
        "revoke", help="Take back an invitation nobody used yet"
    )
    revoke.add_argument("invite_id", type=int)

    migrate = admin_sub.add_parser(
        "migrate",
        help="Move what was there before the accounts into one of them",
    )
    migrate.add_argument(
        "--from-shared-state",
        action="store_true",
        help="Move the settings of the page, the projects and the sessions",
    )
    migrate.add_argument(
        "--to-user",
        required=True,
        help="The account that gets them",
    )
    migrate.add_argument(
        "--dry-run",
        action="store_true",
        help="Only show what would move",
    )
    add_home_dir(admin)


def _add_kind_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--limited",
        action="store_true",
        help=(
            "Own work folder and the folders named with --folder, no commands. "
            "Without it the account is trusted: everything works, and in effect it "
            "can read everything on this machine"
        ),
    )
    _add_folder_argument(parser)


def _add_folder_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--folder",
        action="append",
        default=[],
        dest="folders",
        metavar="PATH",
        help=(
            "A folder a limited account may use; repeat for more. "
            "'<machine>: <path>' names one of a connected machine"
        ),
    )
