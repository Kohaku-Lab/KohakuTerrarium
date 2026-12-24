"""``kt serve at-login``: whether the background server starts when this user logs in."""

import argparse
import os
import sys

from kohakuterrarium.serving.at_login.server import ServerStart
from kohakuterrarium.utils.config_dir import config_path


def serve_at_login_cli(args: argparse.Namespace) -> int:
    """Switch the start at login on or off, or say how it stands."""
    start = ServerStart(config_path())
    if start.entries is None:
        print(
            "This account of this system starts nothing at login. With root, a service "
            "does the same: kt service install --host",
            file=sys.stderr,
        )
        return 1
    try:
        match args.at_login_action:
            case "on":
                start.on(_options(args), os.environ)
            case "off":
                start.off()
        print(at_login_line(start))
    except OSError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    if args.at_login_action == "on" and (command := start.entries.to_outlive_logout()):
        print(
            "It ends when you log out. To let it run on, and start with the computer:"
        )
        print(f"  {command}")
    return 0


def at_login_line(start: ServerStart | None = None) -> str:
    """Whether the server starts at login, and the command that changes it."""
    start = start or ServerStart(config_path())
    if start.entries is None:
        return ""
    if start.entries.read(start.name) is None:
        return "KT does not start at login. Switch it on: kt serve at-login on"
    if gone := start.missing():
        return (
            f"The start at login points to nothing, {gone} is not there any more. "
            "Switch it on again: kt serve at-login on"
        )
    if not start.is_on():
        return f"The start at login is {start.entries.SWITCHED_OFF}."
    options = " ".join(start.options())
    return (
        f"KT starts whenever you log in{f', with {options}' if options else ''}. "
        "Switch it off: kt serve at-login off"
    )


def starts_at_login() -> bool:
    """Whether KT starts at login here."""
    try:
        start = ServerStart(config_path())
        return start.entries is not None and start.is_on() and not start.missing()
    except OSError:
        return False


def can_be_switched_on() -> bool:
    """Whether KT could start at login here and does not."""
    return ServerStart(config_path()).entries is not None and not starts_at_login()


def _options(args: argparse.Namespace) -> list[str]:
    """What was asked for on the command line, as options of ``kt serve start``."""
    options = []
    for name, usual in (
        ("host", "127.0.0.1"),
        ("port", 8001),
        ("log_level", "INFO"),
        ("mode", "standalone"),
        ("lab_bind", ""),
    ):
        if (value := getattr(args, name)) != usual:
            options += [f"--{name.replace('_', '-')}", str(value)]
    return [*options, "--no-resume"] if args.no_resume else options


__all__ = [
    "at_login_line",
    "can_be_switched_on",
    "serve_at_login_cli",
    "starts_at_login",
]
