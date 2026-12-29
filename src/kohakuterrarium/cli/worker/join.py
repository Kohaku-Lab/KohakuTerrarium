"""``kt join``: this computer becomes a machine of a KohakuTerrarium in another network."""

import argparse
import asyncio
import os
import platform
import sys
from typing import Any

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.words.layout import facts, wrapped
from kohakuterrarium.cli.worker.lab_client import lab_client_cli
from kohakuterrarium.machines.joined.asking import answer_to, ask
from kohakuterrarium.machines.joined.errors import JoinError
from kohakuterrarium.machines.joined.joining import move
from kohakuterrarium.machines.joined.places import Place, keep, pairings, places
from kohakuterrarium.utils.console import is_terminal

LINE = 78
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
_STATES = {
    "connected": "connected",
    "lost": "the connection is lost, it tries again",
    "not_yet": "not connected, it tries again",
    "parted": "disconnected at {host} by its user",
    "removed": "removed at {host} by its user",
}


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
    if args.foreground or place.start.entries is None:
        place.start.stop()
        return lab_client_cli(_worker_of(place))
    place.run()
    runs = "This computer works for that KT now, and again whenever you log in."
    print(say(runs))
    rows = (
        ("name there", place.name),
        ("log", place.start.log),
        ("to undo", f"kt join --leave --name {place.name}"),
    )
    print("\n".join(facts((say(label), value) for label, value in rows)))
    if command := place.start.entries.to_outlive_logout():
        ends = (
            "It ends when you log out. To let it run on, and start with the computer: "
            "{command}"
        )
        print(say(ends, command=command))
    return 0


async def _pair(args: argparse.Namespace) -> Place:
    """Bring the code there and wait for the answer."""
    name = args.name.strip() or platform.node().strip() or "machine"
    asked = await ask(args.address, args.code, name, pairings())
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
            asyncio.run(move(place, args.address, start=not args.foreground))
        except JoinError as exc:
            refused = exc
            if exc.reason != "another_host":
                break
            continue
        _say_where(place)
        if args.foreground and not place.file.state()["runs"]:
            return lab_client_cli(_worker_of(place))
        return 0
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
    row, ended = found[0].row() or {}, found[0].leave()
    left = "This computer works for {host} no more."
    print(say(left, host=row.get("host", "")))
    if not ended:
        print(say("It still runs in a terminal; end it there with Ctrl+C."))
    print(say("Kept: {folder}", folder=found[0].home))
    return 0


def _status() -> int:
    rows = [row for place in places() if (row := place.row())]
    for row in rows:
        print(f"{row['name']}: {row['host']} ({row['address']}), {_stands(row)}")
    if not rows:
        print(say("This computer has joined no other KT."))
        print(say("To join one: {command}", command="kt join <address> <code>"))
    return 0


def _stands(row: dict[str, Any]) -> str:
    if not row["runs"]:
        return say("not running")
    return say(_STATES.get(row["state"], "starting"), host=row["host"])


def _named(name: str) -> list[Place]:
    return [one for one in places() if name in ("", one.name)]


__all__ = ["REASONS", "join_cli"]
