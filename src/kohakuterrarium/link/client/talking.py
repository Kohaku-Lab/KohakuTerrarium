"""What an agent in its seat says, reads and has done."""

import argparse
import json
import re
from typing import Any

from kohakuterrarium.link.client.printing import show_messages, text_of
from kohakuterrarium.link.client.seats import my_place
from kohakuterrarium.link.client.server import LinkError
from kohakuterrarium.link.client.texts import (
    CALL,
    NO_TEXT,
    SKILL,
    as_typed,
    codex_rules,
)
from kohakuterrarium.link.client.waking import warn_if_deaf

# What makes a creature do something that ends later.
_ENDS_LATER = {"kt_start", "kt_send", "group_add_node", "group_send", "send_channel"}


def who_cmd(args: argparse.Namespace) -> None:
    here = my_place(args.as_name).ask("who")
    if args.json:
        print(json.dumps(here))
        return
    you = here["you"]
    if you.get("whole_kt"):
        _show_whole_kt(here)
        return
    kind = "privileged" if you["privileged"] else "normal"
    print(f"You: {you['name']} ({kind})")
    for creature in here["creatures"]:
        config = creature.get("config", creature["name"])
        notes = [config] if config != creature["name"] else []
        notes += [creature["state"]]
        notes += ["privileged"] if creature["privileged"] else []
        notes += ["outside KT"] if creature["guest"] else []
        print(f"{creature['name']}  {', '.join(notes)}")
    for channel in here["channels"]:
        heard = "" if channel["listening"] else " (you do not listen)"
        print(f"#{channel['name']}{heard}  {channel['description']}".rstrip())


def _show_whole_kt(here: dict[str, Any]) -> None:
    print(f"You: {here['you']['name']} (the whole KT)")
    if here["managers"]:
        print(f"Also looking after KT: {', '.join(here['managers'])}")
    for session in here["sessions"]:
        states = "; ".join(f"{c['name']} {c['state']}" for c in session["creatures"])
        place = session["folder"]
        if machine := session.get("machine"):
            place += f" on {machine}"
        print(f'"{session["title"]}" in {place}: {states}')
        print(f"    in commands: {session['name']}")
    if not here["sessions"]:
        print("No session is running.")


def send_cmd(args: argparse.Namespace) -> None:
    place, reply = my_place(args.as_name), {}
    if args.reply:
        reply = {"reply_to": args.reply}
    sent = place.ask("send", to=args.to, text=text_of(args, NO_TEXT), **reply)
    said = sent.get("text") or f"Sent to {sent['to']}."
    if sent.get("quoted") is False and reply:
        said += f" It quotes nothing: there is no message {args.reply}."
    print(json.dumps(sent) if args.json else said)
    warn_if_deaf(place, args.json)


def decide_cmd(args: argparse.Namespace) -> None:
    place, allow = my_place(args.as_name), args.command == "allow"
    if not place.load().get("whole_kt"):
        raise LinkError(
            "You were not invited to the whole KT, so the user decides that. Tell them "
            'what waits: kt-link send user "text"'
        )
    done = place.ask("decide", to=args.to, allow=allow)
    print(json.dumps(done) if args.json else done["text"])


def read_cmd(args: argparse.Namespace) -> None:
    place = my_place(args.as_name)
    at = {"at": args.where} if args.where else {}
    if at and place.load().get("whole_kt"):
        found = place.ask("read", **at, last=args.last)
        print(json.dumps(found) if args.json else found["text"])
        return
    last = args.last if args.last or args.after else 20
    found = place.ask("read", after=args.after, last=last, **at)
    show_messages(found["messages"], place.load()["name"], args.json)
    if not found["messages"] and not args.json:
        print("Nothing was said.")


def listen_cmd(args: argparse.Namespace) -> None:
    on = args.command == "listen"
    channel, place = args.channel.removeprefix("#"), my_place(args.as_name)
    place.ask("listen", channel=channel, on=on)
    shown = channel if place.load().get("whole_kt") else f"#{channel}"
    print(f"You {'listen' if on else 'no longer listen'} to {shown}.")


def tools_cmd(args: argparse.Namespace) -> None:
    tools = my_place(args.as_name).ask("tools")["tools"]
    if args.json:
        print(json.dumps(tools))
        return
    for tool in tools:
        print(f"{tool['name']}: {tool['description']}")
        print(f"    {json.dumps(tool['parameters'].get('properties', {}))}")
    print(as_typed(f"Run one: {CALL.format('TOOL')}"))


def _run_tool(args: argparse.Namespace, tool: str, values: dict) -> None:
    place = my_place(args.as_name)
    result = place.ask("call", tool=tool, args=values)
    print(json.dumps(result) if args.json else result["text"])
    if result["failed"]:
        raise SystemExit(1)
    if tool in _ENDS_LATER:
        warn_if_deaf(place, args.json)


def call_cmd(args: argparse.Namespace) -> None:
    words = args.values
    if words and not words[0].startswith("{") and words != ["-"]:
        tools = my_place(args.as_name).ask("tools")["tools"]
        known = [t["parameters"] for t in tools if t["name"] == args.tool]
        _run_tool(args, args.tool, _named_values(words, known[0] if known else {}))
        return
    args.text = " ".join(words) if words else None
    try:
        values = json.loads(text_of(args).strip() or "{}")
    except ValueError as exc:
        raise LinkError(
            f"The arguments are not JSON: {exc}. Without JSON: "
            f"{CALL.format(args.tool)}"
        ) from exc
    _run_tool(args, args.tool, values)


def _named_values(words: list[str], schema: dict[str, Any]) -> dict[str, Any]:
    """``NAME=VALUE`` and ``NAME.INNER=VALUE`` as arguments of the declared types.

    A text that is given more than once has a line for each.
    """
    values: dict[str, Any] = {}
    for word in words:
        name, equals, text = word.partition("=")
        if not equals or not name:
            raise LinkError(f'{word!r} is not NAME=VALUE. Quote it: "NAME=two words"')
        *outer, last = name.split(".")
        into, about = values, schema
        for part in outer:
            about = about.get("properties", {}).get(part, {})
            into = into.setdefault(part, {})
            if not isinstance(into, dict):
                raise LinkError(f"{part!r} is given both as a value and with parts")
        kind = about.get("properties", {}).get(last, {}).get("type")
        value: Any = f"{into[last]}\n{text}" if last in into else text
        if kind != "string":
            try:
                value = json.loads(text)
            except ValueError:
                pass
        if kind == "array":
            more = value if isinstance(value, list) else [text]
            value = [*into.get(last, []), *more]
        into[last] = value
    return values


def spawn_cmd(args: argparse.Namespace) -> None:
    task = text_of(args, 'The task is missing: kt-link spawn CONFIG "task"')
    if my_place(args.as_name).load().get("whole_kt"):
        title = (
            args.name
            or " ".join(re.split(r"[。，；！？]|[.,;:!?]\s", task.strip())[0].split())[
                :60
            ]
        )
        values = {"with": args.config, "task": task, "title": title}
        for name in ("project", "machine"):
            if given := getattr(args, name):
                values[name] = given
        _run_tool(args, "kt_start", values)
        return
    values: dict[str, Any] = {"config_path": args.config, "task": task}
    if args.name:
        values["name"] = args.name
    if args.channel:
        values["channels"] = [c.removeprefix("#") for c in args.channel]
    _run_tool(args, "group_add_node", values)


def skill_cmd(args: argparse.Namespace) -> None:
    print(as_typed(SKILL), end="")
    print(codex_rules(), end="")
