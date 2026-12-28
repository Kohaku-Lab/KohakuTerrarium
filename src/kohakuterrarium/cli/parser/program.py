"""Options of the commands about the installed program itself."""

from kohakuterrarium.cli.parser.base import help_with
from kohakuterrarium.utils.config_dir import config_path


def add_shims_subparser(subparsers) -> None:
    """Register the ``shims`` subcommand group on the main parser."""
    p = subparsers.add_parser(
        "shims",
        help="Install/inspect terminal shims (kt, kt-ui, kt-cli, kt-tui, kt-link) on PATH",
    )
    sub = p.add_subparsers(dest="shims_command")
    install = sub.add_parser("install", help="Create the shims in a PATH dir")
    install.add_argument(
        "--add-to-path",
        action="store_true",
        help="Also put that dir on the PATH of this user",
    )
    sub.add_parser("status", help="Show shim install + PATH status")
    check = sub.add_parser(
        "check", help="Say when a new terminal starts another kt than this one"
    )
    check.add_argument(
        "--shell",
        default="",
        help="The shell of that terminal (default: yours)",
    )
    sub.add_parser("uninstall", help="Remove shims we created")


def add_open_subparser(subparsers) -> None:
    """Register the ``open`` subcommand on the main parser."""
    parser = subparsers.add_parser(
        "open", help="Open folders or session files in the desktop app"
    )
    parser.add_argument("paths", nargs="+", help="Folders or .kohakutr files")


def add_self_update_subparser(subparsers) -> None:
    """Register launcher-managed self-update options."""
    parser = subparsers.add_parser(
        "self-update",
        help="Update KohakuTerrarium via the launcher's release feed",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Resolve the feed and print latest available; exit 0 if newer, 1 if up-to-date.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Resolve the feed and print what would be installed; do not install.",
    )
    parser.add_argument(
        "--rollback",
        action="store_true",
        help="Revert the active pointer to the previous installed version.",
    )
    parser.add_argument(
        "--channel",
        choices=("stable", "beta", "nightly"),
        default=None,
        help="Persist a new channel before updating (sticky, mirrors the GUI dropdown).",
    )
    parser.add_argument(
        "--feed-url",
        default=None,
        help="Switch to a custom feed URL before updating (sticky).",
    )
    parser.add_argument(
        "--pin",
        default=None,
        help='Persist a pinned version (e.g. "1.5.1"); empty string clears.',
    )


def add_self_uninstall_subparser(subparsers) -> None:
    parser = subparsers.add_parser(
        "self-uninstall",
        help="Remove KohakuTerrarium from this computer; sessions and settings stay",
    )
    help_with(
        parser.add_argument("--purge", action="store_true"),
        "Also remove sessions, settings, keys and packages (all of %(folder)s).",
        folder=config_path(),
    )
    parser.add_argument("-y", "--yes", action="store_true", help="Do not ask.")
