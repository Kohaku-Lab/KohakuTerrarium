"""``kt join``: this computer becomes a machine of a KohakuTerrarium in another network."""

import argparse
import asyncio
import os
import platform
import sys
from pathlib import Path

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.words.layout import wrapped
from kohakuterrarium.cli.worker.lab_client import lab_client_cli
from kohakuterrarium.cli.worker.login_service import install_worker
from kohakuterrarium.cli.worker.standing import LINE, NO_MORE, stands, to_do
from kohakuterrarium.machines.joined.asking import answer_to, ask
from kohakuterrarium.machines.joined.errors import JoinError
from kohakuterrarium.machines.joined.joining import leave, move
from kohakuterrarium.machines.joined.places import (
    Place,
    goes_on_as,
    keep,
    known_as,
    pairings,
    places,
)
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.console import is_terminal

REASONS = {
    "address_wrong": "this is not an address like brave-river.trycloudflare.com",
    "another_host": "another KohakuTerrarium answers there; with a code of that one this "
    "computer can join it too",
    "code_not_valid": "the code is not right, was used or is older than 5 minutes; have the "
    "other KT show a new one",
    "no_answer": "nobody allowed it in time; have the other KT show a new code",
    "no_machines_there": "no KohakuTerrarium lets machines in at this address",
    "not_joined": "this computer has joined no other KT",
    "not_reached": "nothing answers at this address: {detail}",
    "refused": "the user of the other KT refused",
}
REMOVE_THERE = (
    "{host} could not be told: press Remove beside this computer there, under Settings > "
    "Machines."
)


def join_cli(args: argparse.Namespace) -> int:
    """Join a host, take over its new address, leave it, or say how it stands."""
    if args.home_dir:
        os.environ["KT_CONFIG_DIR"] = os.path.abspath(args.home_dir)
    try:
        if args.leave:
            return _leave(args.name)
        if not args.address:
            return _status()
        if args.code or not places():
            return _join(args)
        return _move(args)
    except JoinError as exc:
        why = say(REASONS[exc.reason], detail=reason(exc.detail))
        print(say("Not done: {reason}.", reason=why), file=sys.stderr)
    except OSError as exc:
        print(say("Error: {error}", error=reason(exc)), file=sys.stderr)
    except KeyboardInterrupt:
        print()
    return 1


def _join(args: argparse.Namespace) -> int:
    if not args.code:
        if not is_terminal(sys.stdin):
            raise JoinError("code_not_valid")
        args.code = input(say("Code that the other KT shows: "))
    place = asyncio.run(_pair(args))
    if place.goes_on:
        _say_where(place)
        return 0
    if args.at_login and place.start.entries is None:
        print(say("This system starts nothing at a login. It stays in this terminal."))
    elif args.at_login:
        return install_worker(place.start, {}, place.name)
    place.start.stop()
    return lab_client_cli(_worker_of(place))


def _go_on(place: Place) -> int:
    """Run a worker that does not run: where it starts at login in the background, else
    in this terminal."""
    if place.start.state()["on"]:
        place.run()
        return 0
    return lab_client_cli(_worker_of(place))


async def _pair(args: argparse.Namespace) -> Place:
    """Bring the code there and wait for the answer."""
    name = args.name.strip() or platform.node().strip() or "machine"
    ids = pairings(), known_as(), goes_on_as()
    asked = await ask(args.address, args.code, name, *ids)
    allows = (
        "Creatures of {host} will run on this computer, with its files and programs, "
        "and its user can open a terminal here."
    )
    print("\n".join(wrapped(say(allows, host=asked.host), LINE)))
    print(say("\n{host} must show the same number. Allow it there:", host=asked.host))
    print(f"\n    {asked.number}\n", flush=True)
    joined, given = await answer_to(asked)
    return keep(joined, given)


def _worker_of(place: Place) -> argparse.Namespace:
    """The options of ``kt client`` for a paired worker."""
    return argparse.Namespace(
        host="",
        token="",
        name="",
        home_dir=str(place.home),
        session_dir="",
        heartbeat_interval=5.0,
        log_level=None,
    )


def _move(args: argparse.Namespace) -> int:
    """Give the worker of the host that answers at the address its new address."""
    refused = JoinError("not_joined")
    for place in _named(args.name):
        try:
            asyncio.run(move(place, args.address, start=False))
        except JoinError as exc:
            refused = exc
            if exc.reason != "another_host":
                break
            continue
        _say_where(place)
        return 0 if place.file.state()["runs"] else _go_on(place)
    raise refused


def _say_where(place: Place) -> None:
    row = place.row() or {}
    found = "The same KT ({host}) is at {address} now. This computer looks there."
    print(say(found, host=row.get("host", ""), address=row.get("address", "")))


def _leave(name: str) -> int:
    found = _named(name)
    if not found:
        raise JoinError("not_joined")
    if len(found) > 1:
        print(say("Several are joined; name one with --name:"), file=sys.stderr)
        _status()
        return 2
    host = (found[0].row() or {}).get("host", "")
    ended, is_told = asyncio.run(leave(found[0]))
    print(say(NO_MORE, host=host))
    if not is_told:
        print("\n".join(wrapped(say(REMOVE_THERE, host=host), LINE)))
    if not ended:
        print(say("It still runs in a terminal; end it there with Ctrl+C."))
    print(say("Kept: {folder}", folder=found[0].home))
    return 0


def _status() -> int:
    found = [(place, row) for place in places() if (row := place.row())]
    for place, row in found:
        print(f"{row['name']}: {row['host']} ({row['address']}), {stands(row)}")
        if not row["runs"]:
            own = place.home == Path(os.path.realpath(config_path()))
            folder = "" if own else f' --home-dir "{place.home}"'
            print(f"  {say('To start it: {command}', command=f'kt client{folder}')}")
        for line in to_do(row):
            print(line)
    if not found:
        print(say("This computer has joined no other KT."))
        print(say("To join one: {command}", command="kt join <address> <code>"))
    return 0


def _named(name: str) -> list[Place]:
    return [one for one in places() if name in ("", one.name)]


__all__ = ["REASONS", "join_cli"]
