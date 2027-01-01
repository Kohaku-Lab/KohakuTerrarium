"""``kt gems``: the Gems of this computer, through the running KT server.

A Gem lives in the server, so every command starts one in the background when none
runs. It stays up as long as a Gem lives in it.
"""

import argparse
import math
import os
import sys
import time
from itertools import count
from typing import Any

import httpx

from kohakuterrarium.cli.at_login.switch import can_be_switched_on, starts_at_login
from kohakuterrarium.cli.gem.chat import chat, connect, say_chat
from kohakuterrarium.cli.gem.server import Refused, as_json, ask, headers, typed
from kohakuterrarium.studio.gems.words import a_month, refused, say, trouble, why
from kohakuterrarium.cli.serve.on_demand import ensure_server
from kohakuterrarium.studio.setup.readiness import usable_model
from kohakuterrarium.utils.config_dir import with_home
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.network.address import named
from kohakuterrarium.utils.timing.happenings import rules_in

attach_cli = deferred("kohakuterrarium.terminal.launch.ktui_remote:attach_cli")

WAIT_S = 60
NAMES = ("Opal", "Jade", "Topaz", "Garnet", "Onyx", "Beryl", "Citrine", "Ruby")
_SWITCH = {"on": True, "true": True, "off": False, "false": False}


def gem_cli(args: argparse.Namespace) -> int:
    """Run one ``kt gems`` command."""
    command = getattr(args, "gem_command", None) or "list"
    if getattr(args, "gem", None):
        args.gem = named(args.gem)
    try:
        url = ensure_server()["url"]
        with httpx.Client(
            base_url=url,
            headers=headers(),
            timeout=WAIT_S,
            trust_env=False,
        ) as server:
            if command == "open":
                session_id = ask(server, "POST", f"/{args.gem}/open")["session_id"]
            else:
                answer = _COMMANDS[command](server, args)
                print(as_json(answer) if args.json else _SAY[command](answer))
                return 0
    except (Refused, RuntimeError, httpx.HTTPError) as exc:
        print(refused(str(exc)), file=sys.stderr)
        return 1
    return attach_cli(session_id, url)


def _new(server: httpx.Client, args: argparse.Namespace) -> dict:
    body: dict[str, Any] = {"name": args.name or _free_name(server)}
    body |= {
        key: value
        for key, value in (
            ("purpose", args.purpose),
            ("model", args.model),
            ("creature", args.creature),
        )
        if value
    }
    if args.folders:
        body["looks_after"] = [os.path.abspath(folder) for folder in args.folders]
    settings: dict[str, Any] = {"rhythm": args.rhythm} if args.rhythm else {}
    if args.remember:
        settings["remembers"] = True
    if settings:
        body["settings"] = settings
    return _with_month(server, ask(server, "POST", "", json=body))


def _show(server: httpx.Client, args: argparse.Namespace) -> dict:
    return _with_month(server, ask(server, "GET", f"/{args.gem}"))


def _with_month(server: httpx.Client, gem: dict) -> dict:
    """``gem`` with what it uses in a ``month``, where the server tells it."""
    if gem.get("next_wake") is None:
        return gem
    asked = {"model": gem["model"], "gem": gem["id"]}
    try:
        return {**gem, "month": ask(server, "GET", "/options/month", params=asked)}
    except Refused:
        return gem


def _free_name(server: httpx.Client) -> str:
    """The name of a gem that no Gem has yet."""
    taken = {gem["name"].casefold() for gem in ask(server, "GET", "")}
    rounds = (f"{name} {n}" if n > 1 else name for n in count(1) for name in NAMES)
    return next(name for name in rounds if name.casefold() not in taken)


def _set(server: httpx.Client, args: argparse.Namespace) -> dict:
    about, settings = {}, {}
    known = ask(server, "GET", "/options")["defaults"]
    for pair in args.values:
        key, sign, text = pair.partition("=")
        if not sign:
            raise Refused(say("'{pair}' is not key=value", pair=pair))
        if key == "looks_after":
            about[key] = [os.path.abspath(p) for p in text.split(",") if p]
        elif key == "wakes_on" and key in known:
            settings[key] = _rules(text)
        elif key in known:
            settings[key] = _value(text, known[key])
        else:
            about[key] = text
    if unknown := ", ".join(sorted(set(about) - set(_ABOUT))):
        there = "There is no setting '{name}'. There are: {names}"
        raise Refused(say(there, name=unknown, names=", ".join((*_ABOUT, *known))))
    return ask(server, "PATCH", f"/{args.gem}", json={**about, "settings": settings})


_ABOUT = ("name", "creature", "model", "look", "purpose", "looks_after")


def _switch(text: str) -> bool:
    word = text.strip().lower()
    if word not in _SWITCH:
        raise Refused(say("'{value}' is not on or off", value=text))
    return _SWITCH[word]


def _rules(text: str) -> list[dict[str, Any]]:
    """What happens on a phone and wakes it: ``when charging; when tag desk``."""
    try:
        return rules_in(text)
    except ValueError as exc:
        raise Refused(str(exc)) from exc


def _number(text: str) -> int | float:
    number = float(text)
    if not math.isfinite(number):
        raise ValueError(text)
    return int(number) if number.is_integer() else number


def _value(text: str, default: Any) -> Any:
    """``text`` as a value of the kind the setting has."""
    try:
        if isinstance(default, list):
            parts = [part.strip() for part in text.split(",") if part.strip()]
            return [p if ":" in p else float(_number(p)) for p in parts]
        if isinstance(default, bool):
            return _switch(text)
        if isinstance(default, (int, float)):
            return _number(text)
    except ValueError as exc:
        raise Refused(say("'{value}' is not a number", value=text)) from exc
    return text


def _work(server: httpx.Client, args: argparse.Namespace) -> list:
    path = f"/{args.gem}/work"
    if args.what:
        body = {"what": " ".join(args.what)}
        if args.wake:
            body["wake"] = args.wake
        return [ask(server, "POST", path, json=body)]
    return [i for i in ask(server, "GET", path) if i["state"] in _OPEN]


_OPEN = ("idea", "open", "waiting")
_COMMANDS = {
    "list": lambda server, args: ask(server, "GET", ""),
    "new": _new,
    "show": _show,
    "wake": lambda server, args: ask(server, "POST", f"/{args.gem}/wake"),
    "rest": lambda server, args: ask(
        server, "POST", f"/{args.gem}/rest", json={"end": args.end}
    ),
    "remove": lambda server, args: ask(server, "DELETE", f"/{args.gem}"),
    "diary": lambda server, args: ask(
        server, "GET", f"/{args.gem}/diary", params={"limit": args.n}
    ),
    "work": _work,
    "connect": connect,
    "chat": chat,
    "set": _set,
}


# Words


def _time(at: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(at))


def _say_gem(gem: dict) -> str:
    coming = gem.get("next_wake")
    if coming is None:
        return say("{name}: lives in another KT that is running now", name=gem["name"])
    text = say(
        "{name}: {state}, wakes {when} ({why}), {open} open",
        name=gem["name"],
        state=say(gem["state"]),
        when=_time(coming["at"]),
        why=why(coming["why"]),
        open=gem["open_entries"],
    )
    if gem["unopened_results"]:
        text += say(", {count} unread", count=gem["unopened_results"])
    lines = [text]
    if failed := gem["trouble"]:
        lines.append("  " + say("last wake failed: {error}", error=trouble(failed)))
        if failed["kind"] == "model":
            lines += _without_model(gem["name"])
    return "\n".join(lines)


def _without_model(name: str) -> list[str]:
    return [
        say("It cannot work yet: KT has no provider. Add one, then wake it:"),
        "  kt setup",
        f"  kt gems wake {typed(name)}",
    ]


def _say_month(gem: dict) -> list[str]:
    told = gem.get("month")
    return [f"  {a_month(told, gem['settings']['rhythm'])}"] if told else []


def _say_wake(gem: dict) -> str:
    if not (gem["model"] or gem["creature"] or usable_model()):
        return "\n".join(_without_model(gem["name"]))
    command = f"kt gems diary {typed(gem['name'])}"
    return "\n".join(
        [
            say("{name} is waking up now.", name=gem["name"]),
            say("What it did, once it is done: {command}", command=command),
        ]
    )


def _say_new(gem: dict) -> str:
    """The new Gem, and what can be done with it next."""
    name = typed(gem["name"])
    lines = [_say_gem(gem), *_say_month(gem), ""]
    if not (gem["model"] or gem["creature"] or usable_model()):
        lines += [*_without_model(gem["name"]), ""]
    lines += [
        say("Talk with it: {command}", command=f"kt gems open {name}"),
        say(
            "In Discord, Telegram or QQ too: {command}",
            command=f"kt gems connect {name}",
        ),
        say("It lives in the KT server, which runs in the background now."),
    ]
    if starts_at_login():
        lines.append(say("KT starts by itself whenever you log in."))
        return "\n".join(lines)
    asleep = "After a restart of the computer it sleeps until KT runs again: {command}"
    lines.append(say(asleep, command=with_home("kt serve start")))
    if can_be_switched_on():
        alone = "To start KT by itself whenever you log in: {command}"
        lines.append(say(alone, command=with_home("kt serve at-login on")))
    return "\n".join(lines)


def _say_list(gems: list[dict]) -> str:
    empty = "No Gems yet. Set one up: {command}"
    return "\n".join(map(_say_gem, gems)) or say(empty, command="kt gems new")


def _say_whole(gem: dict) -> str:
    shown = {key: gem[key] or say("(default)") for key in _ABOUT[1:-1] if key in gem}
    everything = say("(the whole KT alike)")
    shown["looks_after"] = ",".join(gem["looks_after"]) or everything
    shown |= {key: _typed(value) for key, value in gem["settings"].items()}
    how = f"kt gems set {typed(gem['name'])} key=value"
    return "\n".join(
        [
            _say_gem(gem),
            *_say_month(gem),
            *(f"  {key}={value}" for key, value in shown.items()),
            say("To change something of it: {command}", command=how),
        ]
    )


def _typed(value: Any) -> str:
    """A setting as ``kt gems set`` takes it."""
    if value in (None, "", []):
        return say("(default)")
    if isinstance(value, bool):
        return "on" if value else "off"
    return ",".join(map(str, value)) if isinstance(value, list) else str(value)


def _say_diary(page: dict) -> str:
    lines = []
    for entry in page["entries"]:
        reasons = " · ".join(map(why, entry["why"]))
        lines.append(f"{_time(entry['started'])}  {reasons}")
        if failed := entry["trouble"]:
            lines.append("  " + say("not finished: {error}", error=trouble(failed)))
        for did in entry["did"]:
            words = " ".join(str(did.get(k) or "") for k in ("do", "title", "text"))
            lines.append(f"  - {' '.join(words.split())}")
        if entry["said"]:
            lines.append(f"  {entry['said']}")
    return "\n".join(lines) or say("Nothing yet.")


def _say_work(items: list) -> str:
    lines = []
    for item in items:
        wake = f"  [{item['wake_text']}]" if item["wake_text"] else ""
        note = f"  {item['note']}" if item["note"] else ""
        lines.append(f"{item['id']} {say(item['state'])}: {item['what']}{wake}{note}")
    return "\n".join(lines) or say("The list is empty.")


_SAY = {
    "list": _say_list,
    "new": _say_new,
    "show": _say_whole,
    "wake": _say_wake,
    "rest": _say_gem,
    "remove": lambda _answer: say("Removed. Its sessions are still in the history."),
    "diary": _say_diary,
    "work": _say_work,
    "connect": say_chat,
    "chat": say_chat,
    "set": _say_whole,
}


__all__ = ["gem_cli"]
