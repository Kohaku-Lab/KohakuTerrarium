"""``kt service --client`` of a user: workers that start at login."""

import argparse
import os
import sys
from pathlib import Path

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.words.layout import facts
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
        print(say("Error: {error}", error=reason(exc)), file=sys.stderr)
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
            print(say("{flag} is needed.", flag=flag), file=sys.stderr)
            return 2
    if args.no_install:
        would = "The worker in {folder} would start whenever you log in. Nothing was changed."
        print(say(would, folder=start.home))
        return 0
    start.stop()
    start.on(settings, os.environ)
    start.start()
    runs = "Worker '{name}' runs now, and again whenever you log in."
    print(say(runs, name=args.name))
    rows = (
        ("settings", start.home / SETTINGS),
        ("log", start.log),
        ("to undo", f"kt service uninstall --client --name {args.name}"),
    )
    print("\n".join(facts((say(name), value) for name, value in rows)))
    if command := start.entries.to_outlive_logout():
        ends = (
            "It ends when you log out. To let it run on, and start with the computer: "
            "{command}"
        )
        print(say(ends, command=command))
    print(
        say("If it is still open in a terminal, end it there: one of a name can join.")
    )
    return 0


def _uninstall(name: str | None) -> int:
    found = _named(name)
    if len(found) > 1:
        several = "Several workers start at login; name one with --name:"
        print(say(several), file=sys.stderr)
        for start in found:
            print(f"  {start.worker}  ({start.home})", file=sys.stderr)
        return 2
    if not found:
        return _status(name)
    start = found[0]
    start.off()
    gone = (
        "Worker '{name}' does not start at login any more, and is stopped."
        if start.stop()
        else "Worker '{name}' does not start at login any more."
    )
    print(say(gone, name=start.worker))
    print(say("Kept: {folder}", folder=start.home))
    return 0


def _status(name: str | None) -> int:
    found = _named(name)
    for start in found:
        print(f"{start.worker}: {_describe(start)}")
        print(f"  {say('folder')}: {start.home}")
    if not found:
        none = (
            "No worker '{name}' of this user starts at login."
            if name
            else "No worker of this user starts at login."
        )
        print(say(none, name=name))
    return 0


def _describe(start: LoginStart) -> str:
    if gone := start.missing():
        return say(
            "points to nothing, {path} is not there any more. Install it again: "
            "{command}",
            path=gone,
            command=f"kt service install --client --name {start.worker}",
        )
    starts = say("starts at login" if start.is_on() else start.entries.SWITCHED_OFF)
    if pid := start.running():
        return say("{starts}, running now (process {pid})", starts=starts, pid=pid)
    return say("{starts}, not running", starts=starts)


def _edit(name: str | None) -> int:
    for start in _named(name):
        file = start.home / SETTINGS
        print(f"{start.worker}: {say('{path} (read at the next start)', path=file)}")
    return 0


def login_note(name: str, home_given: bool = False) -> str:
    """For a worker started by hand: a broken entry, or the offer, once.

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
    offer = say(
        "It can start by itself whenever you log in: switch that on in Settings > "
        "Machines of the host."
    )
    # The command takes the parent of a folder that has the name of the worker.
    below = f' --home-dir "{start.home.parent}"' if start.home.name == name else ""
    if home_given and own_home() and not below:
        return offer
    command = (
        f"kt service install --client --name {name} "
        f"--host-url <address> --host-token <token>{below}"
    )
    return f"{offer}\n{say('Or here with: {command}', command=command)}"


__all__ = ["login_note", "login_service_cli", "starts_at_login"]
