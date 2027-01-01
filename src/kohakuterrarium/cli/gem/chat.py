"""``kt gems connect`` and ``kt gems chat``: a Gem in Discord and other chat apps."""

import argparse
import getpass
import re
import sys
import time
from typing import Any
from urllib.parse import unquote

import httpx

from kohakuterrarium.cli.parser.gem import KINDS
from kohakuterrarium.cli.gem.server import Refused, ask, typed
from kohakuterrarium.studio.gems.words import linked, problem, say
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.network.address import named
from kohakuterrarium.utils.wording.language import system_language

LOOK_EVERY_S = 2


def connect(server: httpx.Client, args: argparse.Namespace) -> dict[str, Any]:
    """Link a bot step by step, then wait for the first word."""
    apps = ask(server, "GET", f"/{args.gem}/chat")["apps"]
    if not apps:
        none = (
            "No installed package brings a chat app. For Discord, Telegram and QQ: "
            "{command}"
        )
        raise Refused(say(none, command="kt install @kt-biome"))
    app = _choose(apps, args.app)
    steps = app.get("steps_i18n", {}).get(system_language()) or app["steps"]
    for number, step in enumerate(steps, 1):
        _tell(f"{number}. {_plain(step)}")
    if missed := _missed(app):
        _tell(missed)
    token = _token(app.get("token_parts") or [])
    body = {"app": app["name"], "token": token, "language": system_language()}
    try:
        link = ask(server, "POST", f"/{args.gem}/chat/links", json=body)
    except Refused as exc:
        why = _plain(problem(exc.problem, app)) if exc.problem else str(exc)
        raise Refused(why) from exc
    name = link["name"]
    _tell("\n" + say("{name} is connected.", name=name))
    for refused in link["problems"]:
        _tell(f"! {_plain(problem(refused, app))}")
    if pair := link["pair"]:
        for line in _pairing(name, pair):
            _tell(line)
    if link["invite_url"]:
        invite = "To have it in a server or group, open: {url}"
        _tell(say(invite, url=link["invite_url"]))
    if not link["pair"] and not link["places"]:
        write = "Then write to {name}: a direct message, or @{name} in a channel."
        _tell(say(write, name=name))
    if link["pair"] or not link["places"]:
        _tell(say("Waiting for it; ctrl+c leaves, and it works all the same."))
    try:
        while not link["places"]:
            time.sleep(LOOK_EVERY_S)
            rows = ask(server, "GET", f"/{args.gem}/chat")["links"]
            link = next((row for row in rows if row["id"] == link["id"]), link)
    except KeyboardInterrupt:
        _tell("")
    return {"apps": apps, "links": [link]}


def _pairing(name: str, pair: dict[str, str]) -> list[str]:
    """How a bot whose owner is not known yet learns who that is."""
    known = "Send this to {name}, so that it knows you: {code}"
    lines = [say(known, name=name, code=pair["code"])]
    if pair["url"]:
        start = "Or open this link, and press Start if it is there: {url}"
        lines.append(say(start, url=pair["url"]))
    return lines


def _missed(app: dict[str, Any] | None) -> str:
    """What to know of an app that loses what is written while KT is off."""
    if app is None or app.get("catches_up", True):
        return ""
    lost = "{app} does not keep what you write while KT is off. Write it again once KT runs."
    return say(lost, app=app["title"])


def _token(parts: list[str]) -> str:
    """The token, asked for by its parts; only the last one is a secret then."""
    if is_terminal(sys.stdin):
        said = []
        for name in parts[:-1]:
            print(f"{name}: ", end="", file=sys.stderr, flush=True)
            said.append(sys.stdin.readline())
        last = f"{parts[-1]}: " if parts else say("Token (it is not shown): ")
        said.append(getpass.getpass(last))
    else:
        said = [sys.stdin.readline()]
        if ":" not in said[0]:
            said += [sys.stdin.readline() for _ in parts[1:]]
    return ":".join(filter(None, (one.strip() for one in said)))


def chat(server: httpx.Client, args: argparse.Namespace) -> dict[str, Any]:
    """Show the places, after changing what the flags name."""
    path = f"/{args.gem}/chat"
    links = ask(server, "GET", path)["links"]
    if args.disconnect:
        link = _named(links, args.disconnect, "name", _NO_BOT)
        ask(server, "DELETE", f"{path}/links/{link['id']}")
    if args.check:
        for link in links:
            ask(server, "POST", f"{path}/links/{link['id']}/check")
    change = _change_of(args)
    if (change or args.hear or args.ignore or args.forget) and not args.place:
        raise Refused(say("Name the place as well: {command}", command="--place NAME"))
    if args.place:
        rows = [{**p, "link": link["id"]} for link in links for p in link["places"]]
        place = _named(rows, args.place, "address", _NO_PLACE)
        if args.hear or args.ignore:
            change["people"] = _people(place, args.hear, args.ignore)
        where = f"{path}/links/{place['link']}/places/{named(place['id'])}"
        if args.forget:
            ask(server, "DELETE", where)
        elif change:
            ask(server, "PATCH", where, json=change)
    return {**ask(server, "GET", path), "gem": unquote(args.gem)}


def say_chat(answer: dict[str, Any]) -> str:
    lines = []
    apps = {app["name"]: app for app in answer.get("apps", ())}
    for link in answer["links"]:
        app = apps.get(link["app"])
        lines.append(f"{link['name']} ({link['app']}): {linked(link['state'])}")
        lines += [f"  ! {_plain(problem(p, app))}" for p in link["problems"]]
        if pair := link.get("pair"):
            lines += [f"  {line}" for line in _pairing(link["name"], pair)]
        if code := link.get("place_code"):
            more = "For a group: add {name} to it and write there once: @{name} {code}"
            lines.append(f"  {say(more, name=link['name'], code=code)}")
        if missed := _missed(app):
            lines.append(f"  {missed}")
        for place in link["places"]:
            where = place["address"]
            if place["where"]:
                where = say("{address} in {where}", address=where, where=place["where"])
            lines.append(f"  {where}  {say(KINDS[place['kind']])}")
            heard = ", ".join(place["people"].values()) or say("nobody")
            if place["everybody"] and place["kind"] == "group":
                heard = say("everybody")
            lines.append("    " + say("heard: {names}", names=heard))
            if place["passers_by"]:
                names = ", ".join(place["passers_by"].values())
                lines.append(
                    "    " + say("wrote there and is not heard: {names}", names=names)
                )
            if place["problem"]:
                lines.append(f"    ! {_plain(problem(place['problem'], app))}")
            if waits := place.get("waits"):
                line = "waiting in KT to be sent: {count}. {why}"
                why = "" if place["problem"] else _plain(problem(waits["why"], app))
                lines.append("    " + say(line, count=waits["count"], why=why).rstrip())
    return "\n".join(lines) or say(
        "Not in a chat app yet: {command}",
        command=f"kt gems connect {typed(answer['gem'])}",
    )


def _choose(apps: list[dict[str, Any]], name: str | None) -> dict[str, Any]:
    names = ", ".join(app["name"] for app in apps)
    if name is None:
        if len(apps) == 1:
            return apps[0]
        if not is_terminal(sys.stdin):
            raise Refused(say("Choose the chat app with --app: {names}", names=names))
        name = _asked(apps)
    for app in apps:
        if name.casefold() in (app["name"].casefold(), app["title"].casefold()):
            return app
    raise Refused(
        say("No chat app '{name}'. There are: {names}", name=name, names=names)
    )


def _asked(apps: list[dict[str, Any]]) -> str:
    """The app the user picks, by its number or its name."""
    for number, app in enumerate(apps, 1):
        _tell(f"{number}. {app['title']}")
    print(f"{say('Chat app')} [1]: ", end="", file=sys.stderr, flush=True)
    said = sys.stdin.readline().strip() or "1"
    numbered = said.isdecimal() and 1 <= int(said) <= len(apps)
    return apps[int(said) - 1]["name"] if numbered else said


def _change_of(args: argparse.Namespace) -> dict[str, Any]:
    change: dict[str, Any] = {}
    if args.kind:
        change["kind"] = args.kind
    if args.everybody:
        change["everybody"] = args.everybody == "on"
    if args.collect is not None:
        change["collect_seconds"] = args.collect
    if args.typing:
        change["shows_typing"] = args.typing == "on"
    return change


def _people(place: dict[str, Any], hear: str | None, ignore: str | None) -> dict:
    people = dict(place["people"])
    if hear:
        rows = [{"id": k, "name": v} for k, v in place["passers_by"].items()]
        person = _named(rows, hear, "name", _NOT_THERE)
        people[person["id"]] = person["name"]
    if ignore:
        rows = [{"id": k, "name": v} for k, v in people.items()]
        del people[_named(rows, ignore, "name", _NOT_HEARD)["id"]]
    return people


_NO_BOT = "There is no bot '{name}'. There are: {names}"
_NO_PLACE = "There is no place '{name}'. There are: {names}"
_NOT_THERE = "Nobody called '{name}' wrote there. Those who did: {names}"
_NOT_HEARD = "Nobody called '{name}' is heard there. Those who are: {names}"


def _named(rows: list[dict], name: str, key: str, missing: str) -> dict[str, Any]:
    """The row called ``name``; a leading ``#`` may be left out."""
    wanted = name.casefold().lstrip("#")
    for row in rows:
        if row[key].casefold().lstrip("#") == wanted:
            return row
    known = ", ".join(row[key] for row in rows) or say("none")
    raise Refused(say(missing, name=name, names=known))


def _tell(text: str) -> None:
    """Words on the way; the answer itself goes to stdout."""
    print(text, file=sys.stderr, flush=True)


def _plain(text: str) -> str:
    """Markdown as it reads in a terminal."""
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", text)
    return text.replace("**", "")


__all__ = ["add_chat_commands", "chat", "connect", "say_chat"]
