"""Options of ``kt admin``."""

import argparse

from kohakuterrarium.cli.parser.base import add_home_dir


def add_admin_subparser(subparsers: argparse._SubParsersAction) -> None:
    """Mount the ``kt admin`` parser tree."""
    admin = subparsers.add_parser(
        "admin",
        help="Operator administration — auth secrets, users, invitations, migrations",
    )
    admin_sub = admin.add_subparsers(dest="admin_command", required=False)

    admin_sub.add_parser(
        "set-host-token",
        help="Generate + save a new host_token in <config_dir>/config.toml",
    )
    admin_sub.add_parser(
        "set-admin-token",
        help="Generate + save a new admin_token in <config_dir>/config.toml",
    )
    show = admin_sub.add_parser(
        "show-host-token",
        help="Print the current host_token to stdout (requires --yes)",
    )
    show.add_argument(
        "--yes",
        action="store_true",
        help="Confirm you want to see the token in cleartext",
    )
    admin_sub.add_parser(
        "rotate-host-token",
        help="Generate + save a new host_token; existing clients lose access",
    )

    qr = admin_sub.add_parser(
        "show-host-qr",
        help=(
            "Print a QR code (ASCII art) that mobile clients scan to "
            "pair with this host.  Encodes the host URL + host_token "
            "as a ``ktconnect://`` URI."
        ),
    )
    qr.add_argument(
        "--url",
        default="",
        help=(
            "Public URL of this host (e.g. ``https://kt.home.lan:8001``). "
            "Defaults to ``http://<lan-ip>:8001`` when omitted; lookup is "
            "best-effort and may not pick the right interface on multi-NIC "
            "hosts — pass --url explicitly if so."
        ),
    )
    qr.add_argument(
        "--yes",
        action="store_true",
        help="Confirm you want to print the host_token in plaintext via QR",
    )

    users = admin_sub.add_parser("users", help="User account management")
    users_sub = users.add_subparsers(dest="users_command", required=True)
    add_user = users_sub.add_parser("add", help="Create a new user")
    add_user.add_argument("username")
    add_user.add_argument(
        "--role",
        choices=["user", "admin"],
        default="user",
        help="Role for the new user (default: user)",
    )
    _add_kind_arguments(add_user)
    users_sub.add_parser("list", help="List all users")
    grant = users_sub.add_parser("grant", help="Promote a user to admin")
    grant.add_argument("username")
    demote = users_sub.add_parser("demote", help="Demote an admin to user")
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
    disable = users_sub.add_parser(
        "disable", help="Disable a user (sessions are revoked)"
    )
    disable.add_argument("username")
    enable = users_sub.add_parser("enable", help="Re-enable a disabled user")
    enable.add_argument("username")
    reset = users_sub.add_parser(
        "reset-password", help="Set a new password and sign the user out everywhere"
    )
    reset.add_argument("username")
    delete = users_sub.add_parser(
        "delete", help="Delete a user (cascades sessions + API tokens)"
    )
    delete.add_argument("username")
    delete.add_argument(
        "--yes",
        action="store_true",
        help="Skip the interactive confirmation prompt",
    )

    invitations = admin_sub.add_parser(
        "invitations", help="Invitation token management"
    )
    inv_sub = invitations.add_subparsers(dest="inv_command", required=True)
    create = inv_sub.add_parser("create", help="Create a new invitation")
    create.add_argument(
        "--role",
        choices=["user", "admin"],
        default="user",
        help="Role for the user who consumes this invitation",
    )
    _add_kind_arguments(create)
    create.add_argument(
        "--expires-in-hours",
        type=int,
        default=None,
        help="Invitation expires after this many hours (default: never)",
    )
    inv_sub.add_parser("list", help="List unused invitations")
    revoke = inv_sub.add_parser("revoke", help="Revoke an unused invitation by id")
    revoke.add_argument("invite_id", type=int)

    migrate = admin_sub.add_parser(
        "migrate",
        help="Move shared-state UI prefs, projects and sessions into a user namespace",
    )
    migrate.add_argument(
        "--from-shared-state",
        action="store_true",
        help="Migrate the shared <config_dir>/ui_prefs.json, projects.json and sessions/ dir",
    )
    migrate.add_argument(
        "--to-user",
        required=True,
        help="Target username (must exist in auth.db)",
    )
    migrate.add_argument(
        "--dry-run",
        action="store_true",
        help="Print what would be moved without touching the filesystem",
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
