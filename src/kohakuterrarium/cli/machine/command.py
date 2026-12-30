"""``kt machine``: add a server with its SSH login, see how they stand, take one away."""

import argparse
import os
import sys
import time
from typing import Any, TextIO

import httpx

from kohakuterrarium.cli.config.prompts import confirm
from kohakuterrarium.cli.machine.asking import NoServerError, RefusedError, RunningKT
from kohakuterrarium.cli.machine.own_key import puts_key
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.words.layout import cells, wrapped
from kohakuterrarium.hypha.words import MEETS
from kohakuterrarium.machines.by_ssh.words import STEPS
from kohakuterrarium.utils.config_dir import with_home
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.wording.signs import signs_shown

LINE = 78
_LOOK_S = 0.5
STATES = {
    "connected": "connected",
    "again": "not reached, KT tries again by itself",
    "stopped": "waits for you",
    "off": "disconnected by you",
}


def machine_cli(args: argparse.Namespace) -> int:
    """Run one ``kt machine`` action against the running server."""
    if args.home_dir:
        os.environ["KT_CONFIG_DIR"] = os.path.abspath(args.home_dir)
    try:
        kt = RunningKT()
        match args.machine_action:
            case "add":
                return _add(kt, args.server, args.folder)
            case "again":
                one = _named(kt, args.name)
                kt.ask("POST", f"/{one['id']}/again")
                return _follow(kt, one["id"])
            case "remove":
                there = not args.keep
                return _remove(kt, args.name, there=there, anyway=args.anyway)
        return _list(kt)
    except NoServerError:
        stopped = "KT is not running. Start it: {command}"
        print(say(stopped, command=with_home("kt serve start")), file=sys.stderr)
    except RefusedError as exc:
        _print_why(exc.reason)
    except httpx.HTTPError as exc:
        print(say("The server does not answer: {error}", error=exc), file=sys.stderr)
    except KeyboardInterrupt:
        print()
        print(say("KT goes on with it. See it with: {command}", command="kt machine"))
    return 1


def _named(kt: RunningKT, name: str) -> dict[str, Any]:
    for one in kt.servers():
        if name in (one["id"], one["name"], one["text"]):
            return one
    message = say(
        "There is no server {name}. The list: {command}",
        name=name,
        command="kt machine",
    )
    raise RefusedError({"message": message})


def _add(kt: RunningKT, text: str, folder: str) -> int:
    added = kt.ask("POST", "", {"text": text, "folder": folder})
    return _follow(kt, added["id"])


def _follow(kt: RunningKT, server_id: str) -> int:
    """Show the steps until it is a machine or the user has to do something."""
    told, tried, gave_key = _Steps(), False, False
    while True:
        one = next((one for one in kt.servers() if one["id"] == server_id), None)
        if one is None:
            print(say("It was removed."))
            return 1
        if one["state"] != "working":
            told.end()
        match one["state"]:
            case "connected":
                _print_there(one)
                return 0
            case "stopped" if one["reason"].get("key"):
                if not _knows(kt, one):
                    return 1
            case "stopped" if one["reason"]["code"] == "already":
                _print_why(one["reason"])
                kt.ask("POST", f"/{server_id}/remove", {"there": False})
                return 1
            case "stopped" if one["reason"]["code"] == "key_wanted" and gave_key:
                refused = "The key lies at {name}, but the server does not take it. The settings of its SSH server (PubkeyAuthentication, AuthorizedKeysFile) or the rights of the home folder there may be the reason."
                _print_why({"message": say(refused, name=one["name"])})
                return 1
            case "stopped" if _can_give_key(one):
                if not puts_key(one):
                    return 1
                gave_key = True
                kt.ask("POST", f"/{server_id}/again")
            case "stopped":
                _print_why(one["reason"])
                again = f"kt machine again {one['name']}"
                print(say("Then: {command}", command=with_home(again)))
                return 1
            case "off":
                print(
                    say("You disconnected it. Settings > Machines connects it again.")
                )
                return 1
            case "again" if not tried:
                tried = True
                _print_why(one["reason"])
                leaves = "KT tries again by itself; Ctrl+C leaves it to KT."
                print(say(leaves), flush=True)
            case "working":
                told.tell(one["step"])
        time.sleep(_LOOK_S)


def _can_give_key(one: dict[str, Any]) -> bool:
    return one["reason"]["code"] == "key_wanted" and is_terminal(sys.stdin)


class _Steps:
    """The steps on lines of their own; on a terminal the last line shows how far it is."""

    def __init__(self) -> None:
        self._name, self._line = "", ""
        self._rewrites = is_terminal(sys.stdout)

    def tell(self, step: dict[str, Any]) -> None:
        if step["name"] != self._name:
            self.end()
            self._name = step["name"]
        elif not self._rewrites:
            return
        if not self._rewrites:
            step = {**step, "library": ""}
        if (line := f"  {_step(step)}") != self._line:
            gap = " " * (cells(self._line) - cells(line))
            self._line = line
            start, end = ("\r", "") if self._rewrites else ("", "\n")
            print(f"{start}{line}{gap}", end=end, flush=True)

    def end(self) -> None:
        """Leave the line as it is."""
        if self._line and self._rewrites:
            print()
        self._name = self._line = ""


def _step(step: dict[str, Any]) -> str:
    facts = {name: signs_shown(str(value)) for name, value in step.items()}
    return say(STEPS[facts.pop("name")], **facts).strip()


def _knows(kt: RunningKT, one: dict[str, Any]) -> bool:
    """Ask once whether a server that is new to this computer is the right one."""
    why = one["reason"]
    host, key = signs_shown(why.get("host", one["text"])), why["key"]
    print("\n".join(wrapped(say(MEETS, host=host), LINE)))
    print(f"\n    {signs_shown(key)}\n")
    if not is_terminal(sys.stdin):
        again = with_home(f"kt machine again {one['name']}")
        asks = "KT asks this in a terminal, or in Settings > Machines. There: {command}"
        print(say(asks, command=again))
        return False
    if not confirm(say("It is this server")):
        return False
    kt.ask("POST", f"/{one['id']}/key", {"key": key})
    return True


def _print_there(one: dict[str, Any]) -> None:
    there = one["there"]
    ready = "{name} is a machine of this KT now. Creatures can run there."
    print(say(ready, name=one["name"]))
    if command := there.get("command"):
        print(say("It runs the KT that was there: {command}", command=command))
    elif there.get("folder"):
        own = "KT there is in {folder} ({megabytes} MB)"
        print(say(own, folder=there["folder"], megabytes=there["megabytes"]))
    away = with_home(f"kt machine remove {one['name']}")
    print(say("To take it away again: {command}", command=away))


def _print_why(why: dict[str, Any], to: TextIO | None = None) -> None:
    said, lines = why.get("message", ""), []
    if (detail := why.get("detail")) and detail not in said:
        lines.append(f"    {signs_shown(detail)}")
    if do := why.get("do"):
        lines += ["", f"    {do}", ""]
    print("\n".join([*wrapped(reason(said), LINE), *lines]), file=to or sys.stderr)


def _remove(kt: RunningKT, name: str, *, there: bool, anyway: bool) -> int:
    one = _named(kt, name)
    print(say("Ending the work there ..."), flush=True)
    path, body = f"/{one['id']}/remove", {"there": there, "anyway": anyway}
    try:
        done = kt.ask("POST", path, body)
    except RefusedError as exc:
        if exc.reason.get("code") != "not_brought":
            raise
        _print_why(exc.reason)
        if not is_terminal(sys.stdin):
            lose = with_home(f"kt machine remove {one['name']} --anyway")
            print(say("To delete it all the same: {command}", command=lose))
            return 1
        if not confirm(say("Delete it and lose that")):
            return 1
        done = kt.ask("POST", path, {**body, "anyway": True})
    print(say("{name} is no machine of this KT any more.", name=one["name"]))
    if done["left"] and not done["reached"]:
        print(say("The server did not answer, so what KT put there stayed."))
    if done["reached"] and not done["left"]:
        print(say("What it put there is deleted."))
    elif done["left"] and done["do"]:
        left = "{folder} is still there. If no other KT uses it, delete it: {command}"
        print(say(left, folder=done["left"], command=done["do"]))
    return 0


def _list(kt: RunningKT) -> int:
    servers = kt.servers()
    for one in servers:
        print(f"{one['name']} ({one['text']}): {_stands(one)}")
        if one["reason"]:
            _print_why(one["reason"], sys.stdout)
    if not servers:
        print(say("No server is a machine of this KT yet."))
        print(say("To add one: {command}", command="kt machine add user@server"))
    return 0


def _stands(one: dict[str, Any]) -> str:
    if one["state"] == "working":
        return _step(one["step"])
    return say(STATES[one["state"]])


__all__ = ["machine_cli"]
