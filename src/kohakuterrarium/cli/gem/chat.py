"""``kt gem connect`` and ``kt gem chat``: a Gem in Discord and other chat apps."""

import argparse
import getpass
import re
import sys
import time
from typing import Any
from urllib.parse import quote, unquote

import httpx

from kohakuterrarium.cli.parser.gem import KINDS
from kohakuterrarium.cli.gem.server import Refused, ask, typed
from kohakuterrarium.cli.gem.words import linked, say
from kohakuterrarium.utils.language import system_language

LOOK_EVERY_S = 2


def connect(server: httpx.Client, args: argparse.Namespace) -> dict[str, Any]:
    """Link a bot step by step, then wait for the first word."""
    apps = ask(server, "GET", f"/{args.gem}/chat")["apps"]
    if not apps:
        none = "No installed package brings a chat app. For Discord and Telegram: {command}"
        raise Refused(say(none, command="kt install @kt-biome"))
    app = _choose(apps, args.app)
    steps = app.get("steps_i18n", {}).get(system_language()) or app["steps"]
    for number, step in enumerate(steps, 1):
        _tell(f"{number}. {_plain(step)}")
    if sys.stdin.isatty():
        token = getpass.getpass(say("Token (it is not shown): "))
    else:
        token = sys.stdin.readline()
    body = {"app": app["name"], "token": token.strip(), "language": system_language()}
    link = ask(server, "POST", f"/{args.gem}/chat/links", json=body)
    name = link["name"]
    _tell("\n" + say("{name} is connected.", name=name))
    for problem in link["problems"]:
        _tell(f"! {_plain(problem['text'])}")
    if pair := link["pair"]:
        if pair["url"]:
            _tell(say("Open this link and press Start: {url}", url=pair["url"]))
        else:
            known = "Send this to {name}, so that it knows you: {code}"
            _tell(say(known, name=name, code=pair["code"]))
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


def chat(server: httpx.Client, args: argparse.Namespace) -> dict[str, Any]:
    """Show the places, after changing what the flags name."""
    path = f"/{args.gem}/chat"
    links = ask(server, "GET", path)["links"]
    if args.disconnect:
        link = _named(links, args.disconnect, "name", "bot")
        ask(server, "DELETE", f"{path}/links/{link['id']}")
    if args.check:
        for link in links:
            ask(server, "POST", f"{path}/links/{link['id']}/check")
    change = _change_of(args)
    if (change or args.hear or args.ignore or args.forget) and not args.place:
        raise Refused("Name the place as well: --place NAME")
    if args.place:
        rows = [{**p, "link": link["id"]} for link in links for p in link["places"]]
        place = _named(rows, args.place, "address", "place")
        if args.hear or args.ignore:
            change["people"] = _people(place, args.hear, args.ignore)
        where = f"{path}/links/{place['link']}/places/{quote(place['id'], safe='')}"
        if args.forget:
            ask(server, "DELETE", where)
        elif change:
            ask(server, "PATCH", where, json=change)
    return {**ask(server, "GET", path), "gem": unquote(args.gem)}


def say_chat(answer: dict[str, Any]) -> str:
    lines = []
    for link in answer["links"]:
        lines.append(f"{link['name']} ({link['app']}): {linked(link['state'])}")
        lines += [f"  ! {_plain(p['text'])}" for p in link["problems"]]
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
                lines.append(f"    ! {_plain(place['problem']['text'])}")
    return "\n".join(lines) or say(
        "Not in a chat app yet: {command}",
        command=f"kt gem connect {typed(answer['gem'])}",
    )


def _choose(apps: list[dict[str, Any]], name: str | None) -> dict[str, Any]:
    names = ", ".join(app["name"] for app in apps)
    if name is None:
        if len(apps) == 1:
            return apps[0]
        if not sys.stdin.isatty():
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
        person = _named(rows, hear, "name", "person who wrote there")
        people[person["id"]] = person["name"]
    if ignore:
        rows = [{"id": k, "name": v} for k, v in people.items()]
        del people[_named(rows, ignore, "name", "person who is heard")["id"]]
    return people


def _named(rows: list[dict], name: str, key: str, what: str) -> dict[str, Any]:
    """The row called ``name``; a leading ``#`` may be left out."""
    wanted = name.casefold().lstrip("#")
    for row in rows:
        if row[key].casefold().lstrip("#") == wanted:
            return row
    known = ", ".join(row[key] for row in rows) or "none"
    raise Refused(f"There is no {what} {name!r}. There are: {known}")


def _tell(text: str) -> None:
    """Words on the way; the answer itself goes to stdout."""
    print(text, file=sys.stderr, flush=True)


def _plain(text: str) -> str:
    """Markdown as it reads in a terminal."""
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", text)
    return text.replace("**", "")


__all__ = ["add_chat_commands", "chat", "connect", "say_chat"]
