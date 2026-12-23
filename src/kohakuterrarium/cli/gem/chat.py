"""``kt gem connect`` and ``kt gem chat``: a Gem in Discord and other chat apps."""

import argparse
import getpass
import re
import sys
import time
from typing import Any
from urllib.parse import quote

import httpx

from kohakuterrarium.cli.gem.server import Refused, ask
from kohakuterrarium.studio.setup.texts import system_language

LOOK_EVERY_S = 2
KINDS = {
    "mine": "only for you: the whole conversation appears there",
    "group": "a group: only what the Gem says there appears there",
}


def add_chat_commands(sub: Any) -> None:
    connect = sub.add_parser("connect", help="Talk to it in a chat app, as Discord")
    connect.add_argument("gem")
    connect.add_argument("--app", help="The chat app; asked for when there are several")
    chat = sub.add_parser("chat", help="Where it is connected, and who is heard there")
    chat.add_argument("gem")
    chat.add_argument("--place", help="Change this place, by the name that is shown")
    chat.add_argument("--kind", choices=KINDS, help="mine: only for you; or a group")
    chat.add_argument("--everybody", choices=("on", "off"), help="Hear all in a group")
    chat.add_argument(
        "--collect", type=float, metavar="SECONDS", help="Wait this long for more words"
    )
    chat.add_argument(
        "--typing", choices=("on", "off"), help="Show that it writes an answer"
    )
    chat.add_argument("--hear", metavar="NAME", help="Hear somebody who wrote there")
    chat.add_argument("--ignore", metavar="NAME", help="Hear somebody no longer")
    chat.add_argument("--forget", action="store_true", help="Leave the place")
    chat.add_argument("--check", action="store_true", help="Connect again now")
    chat.add_argument("--disconnect", metavar="BOT", help="Remove a bot and its token")


def connect(server: httpx.Client, args: argparse.Namespace) -> dict[str, Any]:
    """Link a bot step by step, then wait for the first word."""
    apps = ask(server, "GET", f"/{args.gem}/chat")["apps"]
    if not apps:
        raise Refused(
            "No installed package brings a chat app. For Discord and Telegram: kt install @kt-biome"
        )
    app = _choose(apps, args.app)
    for number, step in enumerate(app["steps"], 1):
        _tell(f"{number}. {_plain(step)}")
    if sys.stdin.isatty():
        token = getpass.getpass("Token (it is not shown): ")
    else:
        token = sys.stdin.readline()
    body = {"app": app["name"], "token": token.strip(), "language": system_language()}
    link = ask(server, "POST", f"/{args.gem}/chat/links", json=body)
    _tell(f"\n{link['name']} is connected.")
    for problem in link["problems"]:
        _tell(f"! {problem}")
    if pair := link["pair"]:
        if pair["url"]:
            _tell(f"Open this link and press Start: {pair['url']}")
        else:
            _tell(f"Send this to {link['name']}, so that it knows you: {pair['code']}")
    if link["invite_url"]:
        _tell(f"To have it in a server or group, open: {link['invite_url']}")
    if link["pair"]:
        _tell("Waiting for it; ctrl+c leaves, and it works all the same.")
    elif not link["places"]:
        _tell(
            f"Then write to {link['name']}: a direct message, or @{link['name']} "
            "in a channel. Waiting for it; ctrl+c leaves, and it works all the same."
        )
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
    return ask(server, "GET", path)


def say_chat(answer: dict[str, Any]) -> str:
    lines = []
    for link in answer["links"]:
        lines.append(f"{link['name']} ({link['app']}): {link['state']}")
        lines += [f"  ! {problem}" for problem in link["problems"]]
        for place in link["places"]:
            where = f" in {place['where']}" if place["where"] else ""
            lines.append(f"  {place['address']}{where}  {KINDS[place['kind']]}")
            heard = ", ".join(place["people"].values()) or "nobody"
            if place["everybody"] and place["kind"] == "group":
                heard = "everybody"
            lines.append(f"    heard: {heard}")
            if place["passers_by"]:
                names = ", ".join(place["passers_by"].values())
                lines.append(f"    wrote there and is not heard: {names}")
            if place["problem"]:
                lines.append(f"    ! {place['problem']}")
    return "\n".join(lines) or "Not in a chat app yet: kt gem connect <name>"


def _choose(apps: list[dict[str, Any]], name: str | None) -> dict[str, Any]:
    names = ", ".join(app["name"] for app in apps)
    if name is None:
        if len(apps) == 1:
            return apps[0]
        raise Refused(f"Choose the chat app with --app: {names}")
    for app in apps:
        if name.casefold() in (app["name"].casefold(), app["title"].casefold()):
            return app
    raise Refused(f"No chat app {name!r}. There are: {names}")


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
