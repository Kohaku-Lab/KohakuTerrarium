"""``kt link``: connect Claude Code, Codex, agy and others to the running server.

``add`` has KT start one as a creature; ``invite`` lets one come in from its own
window, into one session or with ``--kt`` to manage the whole KT. Without a command it
asks which of the three.

This is the user's side; the invited agent uses ``kt-link``.
"""

import argparse
import os
import sys
import textwrap
from datetime import datetime
from functools import partial
from typing import Any

import httpx

from kohakuterrarium.cli.connect.as_creature import add
from kohakuterrarium.cli.parser.link import add_link_subparser
from kohakuterrarium.cli.serve.serve import _current_runtime, look_in_home, loopback_url
from kohakuterrarium.cli.setup.prompts import Left, Prompts, in_terminal
from kohakuterrarium.cli.words import say
from kohakuterrarium.studio.setup.texts import system_language
from kohakuterrarium.utils.config_dir import with_home
from kohakuterrarium.utils.network.address import named


class _Failed(Exception):
    """What went wrong, as one line for the user."""


def _server(url: str) -> str:
    if url:
        return url.rstrip("/")
    runtime = _current_runtime()
    if runtime["alive"]:
        return loopback_url(str(runtime["state"].get("url", ""))).rstrip("/")
    none = (
        "No KT server is running. Start one with `{command}`, or name one with --url."
    )
    raise _Failed(say(none, command=with_home("kt serve start")))


def _request(
    url: str, method: str, path: str, *, timeout: float | None = 30, **kwargs: Any
) -> Any:
    token = os.environ.get("KT_HOST_TOKEN")
    headers = {"X-KT-Host-Token": token} if token else {}
    try:
        answer = httpx.request(
            method,
            f"{url}/api/{path}",
            headers=headers,
            timeout=timeout,
            trust_env=False,
            **kwargs,
        )
    except httpx.HTTPError as exc:
        gone = "KT does not answer at {url} ({reason})."
        raise _Failed(say(gone, url=url, reason=exc)) from exc
    if answer.is_success:
        return answer.json()
    if answer.status_code == 401:
        raise _Failed(say("This server asks for a login. Invite from its web page."))
    try:
        detail = answer.json()["detail"]
    except (ValueError, KeyError, TypeError):
        detail = say("the server answered {code}", code=answer.status_code)
    if isinstance(detail, dict):
        detail = detail.get("message") or detail
    raise _Failed(str(detail))


def _session(url: str, wanted: str) -> str:
    rows = _request(url, "GET", "sessions/active")
    found = [r for r in rows if not wanted or wanted in (r["session_id"], r["name"])]
    if len(found) == 1:
        return found[0]["session_id"]
    if not rows:
        raise _Failed(say("No session is open."))
    names = "\n".join(f"  {r['session_id']}  {r['name']}" for r in rows)
    raise _Failed(f"{say('Say which session with --session:')}\n{names}")


def _invite(url: str, args: argparse.Namespace) -> None:
    at = {"at": args.at or url, "chosen": bool(args.at)}
    if args.kt:
        made = _request(url, "POST", "symbionts/invitations", json=at)
        _give(made, say("manages the whole KT"), args)
        return
    path = f"sessions/{named(_session(url, args.session))}/guests/invitations"
    body = {"privileged": args.privileged, **at}
    made = _request(url, "POST", path, json=body)
    _give(made, say("privileged") if made["privileged"] else say("normal"), args)


def _give(made: dict[str, Any], kind: str, args: argparse.Namespace) -> None:
    paste = "Paste this into your chat with the agent, and add what you want from it"
    print(say(paste))
    print(say("({kind}, works once, within 10 minutes):", kind=kind) + "\n")
    print(textwrap.indent(made["text"], "  "))
    if not args.at and not made.get("there"):
        print(say("For an agent on another machine: --at http://ADDRESS:PORT"))


def _seats(url: str, args: argparse.Namespace) -> tuple[list[dict[str, Any]], int]:
    """Everybody invited to where ``args`` points, and how many codes are unused.

    Without ``--session`` and ``--kt`` that is every open session and the whole KT.
    A seat is ``{who, kind, at, path}``; ``path`` takes it away.
    """
    seats: list[dict[str, Any]] = []
    unused = 0
    if not args.kt:
        rows = _request(url, "GET", "sessions/active")
        if args.session:
            only = _session(url, args.session)
            rows = [row for row in rows if row["session_id"] == only]
        for row in rows:
            base = f"sessions/{named(row['session_id'])}/guests"
            found = _request(url, "GET", base)
            unused += len(found["invitations"])
            for guest in found["guests"]:
                kind = say("privileged") if guest["privileged"] else say("normal")
                path = f"{base}/{named(guest['guest_id'])}"
                seats.append(
                    {"who": guest, "kind": kind, "at": row["name"], "path": path}
                )
    if not args.session:
        found = _request(url, "GET", "symbionts")
        unused += len(found["invitations"])
        kind = say("manages the whole KT")
        for one in found["symbionts"]:
            if not one["left"]:
                path = f"symbionts/{one['id']}"
                seats.append({"who": one, "kind": kind, "at": "", "path": path})
    return seats, unused


def _list(url: str, args: argparse.Namespace) -> None:
    seats, unused = _seats(url, args)
    for seat in seats:
        said = (seat["who"]["name"], seat["kind"], seat["at"], _presence(seat["who"]))
        print("  ".join(part for part in said if part))
    if unused:
        print(say("Invitations not used yet: {count}", count=unused))
    if not seats and not unused:
        print(say("Nobody was invited."))


def _presence(guest: dict[str, Any]) -> str:
    if not guest["here"]:
        return say("away")
    if guest["waiting"]:
        return say("waits for messages")
    since = datetime.fromtimestamp(guest.get("deaf_since") or guest["last_seen"])
    said = "busy since {since}" if guest.get("works") else "not listening since {since}"
    today = since.date() == datetime.now().date()
    return say(said, since=f"{since:%H:%M}" if today else f"{since:%Y-%m-%d %H:%M}")


def _remove(url: str, args: argparse.Namespace) -> None:
    seats, _unused = _seats(url, args)
    wanted = args.guest.removeprefix("@")
    found = [
        seat
        for seat in seats
        if wanted in (seat["who"]["name"], seat["path"].rpartition("/")[2])
    ]
    if len(found) > 1:
        places = "\n".join(f"  {seat['at'] or '--kt'}" for seat in found)
        many = "{name} is in several places. Say which one with --session or --kt:"
        raise _Failed(f"{say(many, name=wanted)}\n{places}")
    if not found:
        names = ", ".join(seat["who"]["name"] for seat in seats) or say("nobody")
        nobody = "There is no '{name}' here. Invited: {names}"
        raise _Failed(say(nobody, name=wanted, names=names))
    _request(url, "DELETE", found[0]["path"])
    print(say("{name} is removed.", name=found[0]["who"]["name"]))


def _add(url: str, args: argparse.Namespace) -> int:
    def session() -> str:
        if not args.session and not _request(url, "GET", "sessions/active"):
            return ""
        return _session(url, args.session)

    return 0 if add(partial(_request, url), session, args) else 1


def _ask(url: str, args: argparse.Namespace) -> int:
    """Which of the three ways, on a terminal; elsewhere they are listed."""
    if not in_terminal():
        for command, about in WAYS:
            print(f"{command}\n  {say(about)}")
        return 0
    title = say("Connect Claude Code, Codex, agy …: what shall it do?")
    picked = Prompts(system_language()).pick(title, [say(about) for _, about in WAYS])
    command, _about = WAYS[picked]
    parser = argparse.ArgumentParser()
    add_link_subparser(parser.add_subparsers())
    chosen = parser.parse_args([*command.split()[1:], "--url", url])
    return _RUN[chosen.link_command](url, chosen) or 0


# What each way is for, by the command that goes it.
WAYS = (
    ("kt link add", "Work in this team: KT starts it as a creature"),
    ("kt link invite", "Come into this session from its own window"),
    ("kt link invite --kt", "Manage the whole KT from its own window"),
)
_RUN = {
    None: _ask,
    "add": _add,
    "invite": _invite,
    "list": _list,
    "remove": _remove,
}


def link_cli(args: argparse.Namespace) -> int:
    """Run ``kt link`` with ``add``, ``invite``, ``list``, ``remove`` or nothing."""
    look_in_home(args)
    try:
        return _RUN[args.link_command](_server(args.url), args) or 0
    except Left:
        return 1
    except _Failed as exc:
        print(exc, file=sys.stderr)
        return 1
