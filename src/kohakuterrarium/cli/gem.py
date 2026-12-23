"""``kt gem``: the Gems of this computer, through the running KT server.

A Gem lives in the server, so every command starts one in the background when none
runs. It stays up as long as a Gem lives in it.
"""

import argparse
import json
import os
import sys
import time
from typing import Any
from urllib.parse import quote

import httpx

from kohakuterrarium.cli.entry.ui import attach_cli
from kohakuterrarium.cli.serve_on_demand import ensure_server
from kohakuterrarium.studio.gems.record.settings import RHYTHMS

WAIT_S = 60


class _Refused(Exception):
    """The server said no; the text is for the user."""


def add_gem_subparser(subparsers: Any) -> None:
    """Wire ``kt gem <subcommand>`` onto the top-level parser."""
    parser = subparsers.add_parser(
        "gem", help="Creatures that look after your whole KT and wake by themselves"
    )
    parser.add_argument(
        "--json", action="store_true", help="Print what the server says"
    )
    sub = parser.add_subparsers(dest="gem_command")

    sub.add_parser("list", help="All Gems, and when each wakes next")
    new = sub.add_parser("new", help="Set up a Gem; it wakes at once")
    new.add_argument("name")
    new.add_argument("--for", dest="purpose", help="What it is for, in your words")
    new.add_argument(
        "--folder", action="append", dest="folders", help="A folder it looks after"
    )
    new.add_argument("--model", help="Model preset; default: your default model")
    new.add_argument("--creature", help="Creature it is made from")
    new.add_argument("--rhythm", choices=RHYTHMS, help="How its days run")

    for name, about in (
        ("show", "Its state and settings"),
        ("open", "Talk to it in the terminal UI"),
        ("wake", "Wake it now"),
        ("remove", "Remove it, its list and its diary; sessions stay"),
    ):
        sub.add_parser(name, help=about).add_argument("gem")
    rest = sub.add_parser("rest", help="Let it rest until the next morning")
    rest.add_argument("gem")
    rest.add_argument("--end", action="store_true", help="End the rest now")
    diary = sub.add_parser("diary", help="What it did, newest first")
    diary.add_argument("gem")
    diary.add_argument("-n", type=int, default=10, help="How many entries")
    work = sub.add_parser("work", help="Its list; with words: a new entry")
    work.add_argument("gem")
    work.add_argument("what", nargs="*")
    work.add_argument("--wake", help="When, such as 'daily 08:30'")
    change = sub.add_parser("set", help="Change a setting: key=value ...")
    change.add_argument("gem")
    change.add_argument("values", nargs="+", metavar="key=value")


def gem_cli(args: argparse.Namespace) -> int:
    """Run one ``kt gem`` command."""
    command = getattr(args, "gem_command", None) or "list"
    if getattr(args, "gem", None):
        args.gem = quote(args.gem, safe="")
    try:
        url = ensure_server()["url"]
        with httpx.Client(
            base_url=url,
            headers=_headers(),
            timeout=WAIT_S,
            trust_env=False,
        ) as server:
            if command == "open":
                session_id = _ask(server, "POST", f"/{args.gem}/open")["session_id"]
            else:
                answer = _COMMANDS[command](server, args)
                print(_as_json(answer) if args.json else _SAY[command](answer))
                return 0
    except (_Refused, RuntimeError, httpx.HTTPError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return attach_cli(session_id, url)


def _headers() -> dict[str, str]:
    token = os.environ.get("KT_HOST_TOKEN")
    return {"X-KT-Host-Token": token} if token else {}


def _ask(server: httpx.Client, method: str, path: str, **more: Any) -> Any:
    response = server.request(method, f"/api/gems{path}", **more)
    if response.is_success:
        return response.json()
    try:
        detail = response.json()["detail"]
    except (KeyError, TypeError, ValueError):
        detail = response.text
    raise _Refused(detail if isinstance(detail, str) else _as_json(detail))


def _as_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def _new(server: httpx.Client, args: argparse.Namespace) -> dict:
    body: dict[str, Any] = {"name": args.name}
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
    if args.rhythm:
        body["settings"] = {"rhythm": args.rhythm}
    return _ask(server, "POST", "", json=body)


def _set(server: httpx.Client, args: argparse.Namespace) -> dict:
    about, settings = {}, {}
    known = _ask(server, "GET", "/options")["defaults"]
    for pair in args.values:
        key, sign, text = pair.partition("=")
        if not sign:
            raise _Refused(f"{pair!r} is not key=value")
        if key == "looks_after":
            about[key] = [os.path.abspath(p) for p in text.split(",") if p]
        elif key in known:
            settings[key] = _value(text, known[key])
        else:
            about[key] = text
    unknown = set(about) - {
        "name",
        "creature",
        "model",
        "color",
        "purpose",
        "looks_after",
    }
    if unknown:
        raise _Refused(f"No setting {', '.join(sorted(unknown))}")
    return _ask(server, "PATCH", f"/{args.gem}", json={**about, "settings": settings})


def _value(text: str, default: Any) -> Any:
    """``text`` as a value of the kind the setting has."""
    try:
        if isinstance(default, list):
            parts = [part.strip() for part in text.split(",") if part.strip()]
            return [p if ":" in p else float(p) for p in parts]
        if isinstance(default, (int, float)):
            number = float(text)
            return int(number) if number.is_integer() else number
    except ValueError as exc:
        raise _Refused(f"{text!r} is not a number") from exc
    return text


def _work(server: httpx.Client, args: argparse.Namespace) -> list:
    path = f"/{args.gem}/work"
    if args.what:
        body = {"what": " ".join(args.what)}
        if args.wake:
            body["wake"] = args.wake
        return [_ask(server, "POST", path, json=body)]
    return [i for i in _ask(server, "GET", path) if i["state"] in _OPEN]


_OPEN = ("idea", "open", "waiting")
_COMMANDS = {
    "list": lambda server, args: _ask(server, "GET", ""),
    "new": _new,
    "show": lambda server, args: _ask(server, "GET", f"/{args.gem}"),
    "wake": lambda server, args: _ask(server, "POST", f"/{args.gem}/wake"),
    "rest": lambda server, args: _ask(
        server, "POST", f"/{args.gem}/rest", json={"end": args.end}
    ),
    "remove": lambda server, args: _ask(server, "DELETE", f"/{args.gem}"),
    "diary": lambda server, args: _ask(
        server, "GET", f"/{args.gem}/diary", params={"limit": args.n}
    ),
    "work": _work,
    "set": _set,
}


# Words


def _time(at: float) -> str:
    return time.strftime("%a %d %b %H:%M", time.localtime(at))


def _say_gem(gem: dict) -> str:
    coming = gem.get("next_wake")
    if coming is None:
        return f"{gem['name']}: lives in another KT that is running now"
    text = f"{gem['name']}: {gem['state']}, wakes {_time(coming['at'])} "
    text += f"({coming['reason']}), {gem['open_entries']} open entries"
    if gem["unopened_results"]:
        text += f", {gem['unopened_results']} new results"
    return text + (f"\n  last wake failed: {gem['error']}" if gem["error"] else "")


def _say_whole(gem: dict) -> str:
    lines = [_say_gem(gem)]
    for key in ("purpose", "creature", "model"):
        lines.append(f"  {key}: {gem[key] or '(default)'}")
    lines.append(f"  looks_after: {', '.join(gem['looks_after']) or '(nothing named)'}")
    lines += [f"  {key} = {value}" for key, value in gem["settings"].items()]
    return "\n".join(lines)


def _say_diary(page: dict) -> str:
    lines = []
    for entry in page["entries"]:
        lines.append(f"{_time(entry['started'])}  {'; '.join(entry['reasons'])}")
        if entry["error"]:
            lines.append(f"  {entry['outcome']}: {entry['error']}")
        for did in entry["did"]:
            words = " ".join(str(did.get(k) or "") for k in ("do", "title", "text"))
            lines.append(f"  - {' '.join(words.split())}")
        if entry["said"]:
            lines.append(f"  {entry['said']}")
    return "\n".join(lines) or "Nothing yet."


def _say_work(items: list) -> str:
    lines = []
    for item in items:
        wake = f"  [{item['wake_text']}]" if item["wake_text"] else ""
        note = f"  {item['note']}" if item["note"] else ""
        lines.append(f"{item['id']} {item['state']}: {item['what']}{wake}{note}")
    return "\n".join(lines) or "The list is empty."


_SAY = {
    "list": lambda gems: "\n".join(map(_say_gem, gems))
    or "No Gem yet. Set one up: kt gem new <name> --for '...' --folder <path>",
    "new": _say_gem,
    "show": _say_whole,
    "wake": _say_gem,
    "rest": _say_gem,
    "remove": lambda _answer: "Removed. Its sessions are still in the history.",
    "diary": _say_diary,
    "work": _say_work,
    "set": _say_whole,
}


__all__ = ["add_gem_subparser", "gem_cli"]
