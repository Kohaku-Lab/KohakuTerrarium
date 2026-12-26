"""``kt serve at-login``: whether the background server starts when this user logs in."""

import argparse
import os
import sys

from kohakuterrarium.cli.words import say
from kohakuterrarium.hosting.at_login.server import ServerStart
from kohakuterrarium.hosting.running_server import start_options
from kohakuterrarium.utils.config_dir import config_path, with_home

_ON = "kt serve at-login on"
_OFF = "kt serve at-login off"


def serve_at_login_cli(args: argparse.Namespace) -> int:
    """Switch the start at login on or off, or say how it stands."""
    start = ServerStart(config_path())
    if start.entries is None:
        print(
            say(
                "This account of this system starts nothing at login. With root, a "
                "service does the same: {command}",
                command="kt service install --host",
            ),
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
        ends = (
            "It ends when you log out. To let it run on, and start with the computer:"
        )
        print(say(ends))
        print(f"  {command}")
    return 0


def at_login_line(start: ServerStart | None = None) -> str:
    """Whether the server starts at login, and the command that changes it."""
    start = start or ServerStart(config_path())
    if start.entries is None:
        return ""
    if start.entries.read(start.name) is None:
        off = "KT does not start at login. Switch it on: {command}"
        return say(off, command=with_home(_ON))
    if gone := start.missing():
        return say(
            "The start at login points to nothing, {path} is not there any more. "
            "Switch it on again: {command}",
            path=gone,
            command=with_home(_ON),
        )
    if not start.is_on():
        return say(f"The start at login is {start.entries.SWITCHED_OFF}.")
    options = " ".join(start.options())
    if not options:
        always = "KT starts whenever you log in. Switch it off: {command}"
        return say(always, command=with_home(_OFF))
    return say(
        "KT starts whenever you log in, with {options}. Switch it off: {command}",
        options=options,
        command=with_home(_OFF),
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
    host = args.host or "127.0.0.1"
    options = start_options(host, args.port, args.log_level, args.mode, args.lab_bind)
    return [*options, "--no-resume"] if args.no_resume else options


__all__ = [
    "at_login_line",
    "can_be_switched_on",
    "serve_at_login_cli",
    "starts_at_login",
]
