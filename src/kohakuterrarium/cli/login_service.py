"""``kt service --client`` of a user: workers that start at login."""

import argparse
import os
import sys
from pathlib import Path

from kohakuterrarium.serving.at_login.worker import SETTINGS, LoginStart, installed
from kohakuterrarium.utils.config_dir import config_path, own_home
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def login_service_cli(args: argparse.Namespace) -> int:
    """Install, uninstall or describe the start at login of this user's workers."""
    try:
        match args.service_command:
            case "install":
                return _install(args)
            case "uninstall":
                return _uninstall(args.name)
            case "edit":
                return _edit(args.name)
            case _:
                return _status(args.name)
    except OSError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


def starts_at_login(name: str | None) -> bool:
    """Whether this user has a worker of that name, or any, that starts at login."""
    return bool(_named(name))


def _named(name: str | None) -> list[LoginStart]:
    """The installed workers of that name, or all of them without a name."""
    return [one for one in installed() if name in (None, one.worker)]


def _home(args: argparse.Namespace) -> Path:
    """The folder of the worker: below ``--home-dir``, the one it has, or KT's own.

    A further worker gets a folder of its own next to KT's.
    """
    if args.home_dir:
        return Path(args.home_dir).expanduser() / args.name
    if known := _named(args.name):
        return known[0].home
    own = config_path()
    if any(one.home == LoginStart(own).home for one in installed()):
        return own.with_name(f"{own.name}-workers") / args.name
    return own


def _install(args: argparse.Namespace) -> int:
    args.name = args.name or "worker-1"
    start = LoginStart(_home(args))
    kept = start.settings()
    settings = {
        "host_url": args.host_url or kept.get("host_url", ""),
        "host_token": args.host_token or kept.get("host_token", ""),
        "client_name": args.name,
    }
    for flag, value in (("--host-url", "host_url"), ("--host-token", "host_token")):
        if not settings[value]:
            print(f"ERROR: {flag} is required for client install", file=sys.stderr)
            return 2
    if args.no_install:
        print(f"Would start the worker of {start.home} whenever you log in.")
        return 0
    start.stop()
    start.on(settings, os.environ)
    start.start()
    print(f"Worker {args.name!r} runs now, and again whenever you log in.")
    print(f"  settings: {start.home / SETTINGS}")
    print(f"  log:      {start.log}")
    if command := start.entries.to_outlive_logout():
        print(
            "  It ends when you log out. To let it run on, and start with the computer:"
        )
        print(f"            {command}")
    print("  If it is still open in a terminal, end it there: one of a name can join.")
    print(f"  undo:     kt service uninstall --client --name {args.name}")
    return 0


def _uninstall(name: str | None) -> int:
    found = _named(name)
    if len(found) > 1:
        print("Several workers start at login; name one with --name:", file=sys.stderr)
        for start in found:
            print(f"  {start.worker}  ({start.home})", file=sys.stderr)
        return 2
    if not found:
        return _status(name)
    start = found[0]
    start.off()
    stopped = start.stop()
    print(
        f"Worker {start.worker!r} does not start at login any more"
        + (", and is stopped." if stopped else ".")
    )
    print(f"Kept: {start.home}")
    return 0


def _status(name: str | None) -> int:
    found = _named(name)
    for start in found:
        print(f"{start.worker}: {_describe(start)}")
        print(f"  folder: {start.home}")
    if not found:
        which = f"No worker {name!r}" if name else "No worker"
        print(f"{which} of this user starts at login.")
    return 0


def _describe(start: LoginStart) -> str:
    if gone := start.missing():
        return (
            f"points to nothing, {gone} is not there any more. "
            f"Install it again: kt service install --client --name {start.worker}"
        )
    starts = "starts at login" if start.is_on() else start.entries.SWITCHED_OFF
    pid = start.running()
    return f"{starts}, running now (process {pid})" if pid else f"{starts}, not running"


def _edit(name: str | None) -> int:
    for start in _named(name):
        print(f"{start.worker}: {start.home / SETTINGS} (read at the next start)")
    return 0


def login_note(name: str, home_given: bool = False) -> str:
    """One line for a worker started by hand: a broken entry, or the offer, once.

    ``home_given``: its folder came with ``--home-dir`` and not from the terminal.
    """
    start = LoginStart(config_path())
    try:
        if start.entries is None:
            return ""
        if start.entries.read(start.name) is not None:
            return f"{name}: {_describe(start)}" if start.missing() else ""
        offered = start.files / "offered"
        if offered.exists():
            return ""
        offered.parent.mkdir(parents=True, exist_ok=True)
        offered.touch()
    except OSError as exc:
        logger.debug("the start at login cannot be read", error=str(exc))
        return ""
    offer = (
        "It can start by itself whenever you log in: switch that on in Settings > "
        "Sites of the host"
    )
    # The command takes the parent of a folder that has the name of the worker.
    below = f' --home-dir "{start.home.parent}"' if start.home.name == name else ""
    if home_given and own_home() and not below:
        return f"{offer}."
    return (
        f"{offer}, or here with: kt service install --client --name {name} "
        f"--host-url <address> --host-token <token>{below}"
    )


__all__ = ["login_note", "login_service_cli", "starts_at_login"]
