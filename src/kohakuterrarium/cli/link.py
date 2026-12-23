"""``kt link``: invite an agent outside KT into the running server.

Into one session, or with ``--kt`` to manage the whole KT.

This is the user's side; the invited agent uses ``kt-link``.
"""

import argparse
import os
import sys
import time
from typing import Any

import httpx

from kohakuterrarium.cli.serve import _current_runtime, loopback_url
from kohakuterrarium.link.lines import join_lines


class _Failed(Exception):
    """What went wrong, as one line for the user."""


def add_link_subparser(subparsers: argparse._SubParsersAction) -> None:
    about = "Invite an agent outside KT (Claude Code, Codex, ...) into a session"
    parser = subparsers.add_parser("link", help=about, description=about)
    commands = parser.add_subparsers(dest="link_command", required=True)
    invite = commands.add_parser("invite", help="Make a one-time invitation")
    invite.add_argument(
        "--privileged",
        action="store_true",
        help="the agent may change the whole group, like a creature you add",
    )
    invite.add_argument("--at", metavar="URL", help="address the agent reaches KT at")
    listing = commands.add_parser("list", help="Show who was invited")
    remove = commands.add_parser("remove", help="Take an agent out")
    remove.add_argument("guest", help="its name")
    for command in (invite, listing, remove):
        command.add_argument(
            "--session", default="", help="id or name; not needed when one is open"
        )
        command.add_argument(
            "--kt",
            action="store_true",
            help="agents that manage the whole KT, not one session",
        )
        command.add_argument("--url", default="", help="the KT server to ask")


def _server(url: str) -> str:
    if url:
        return url.rstrip("/")
    runtime = _current_runtime()
    if runtime["alive"]:
        return loopback_url(str(runtime["state"].get("url", ""))).rstrip("/")
    raise _Failed(
        "No KT server is running. Start one with `kt serve`, or name one with --url."
    )


def _request(url: str, method: str, path: str, **kwargs: Any) -> Any:
    token = os.environ.get("KT_HOST_TOKEN")
    headers = {"X-KT-Host-Token": token} if token else {}
    try:
        answer = httpx.request(
            method,
            f"{url}/api/{path}",
            headers=headers,
            timeout=30,
            trust_env=False,
            **kwargs,
        )
    except httpx.HTTPError as exc:
        raise _Failed(f"KT does not answer at {url} ({exc}).") from exc
    if answer.is_success:
        return answer.json()
    if answer.status_code == 401:
        raise _Failed("This server asks for a login. Invite from its web page.")
    try:
        detail = answer.json()["detail"]
    except (ValueError, KeyError, TypeError):
        detail = f"status {answer.status_code}"
    raise _Failed(str(detail))


def _session(url: str, wanted: str) -> str:
    rows = _request(url, "GET", "sessions/active")
    found = [r for r in rows if not wanted or wanted in (r["session_id"], r["name"])]
    if len(found) == 1:
        return found[0]["session_id"]
    if not rows:
        raise _Failed("No session is open.")
    names = "\n".join(f"  {r['session_id']}  {r['name']}" for r in rows)
    raise _Failed(f"Say which session with --session:\n{names}")


def _invite(url: str, session: str, args: argparse.Namespace) -> None:
    made = _request(
        url,
        "POST",
        f"sessions/{session}/guests/invitations",
        json={"privileged": args.privileged},
    )
    kind = "privileged" if made["privileged"] else "normal"
    _give(made, (args.at or url).rstrip("/"), kind)


def _give(made: dict[str, Any], address: str, kind: str) -> None:
    lines = join_lines(made["code"], address)
    print(f"Give this to the agent ({kind}, once, within 10 minutes):\n")
    print(f"  {lines.join}\n")
    print("On a machine without KT it first needs the program:\n")
    print(f"  {lines.fetch}")
    print(f"  {lines.run}")


def _list(url: str, session: str, args: argparse.Namespace) -> None:
    found = _request(url, "GET", f"sessions/{session}/guests")
    for guest in found["guests"]:
        kind = "privileged" if guest["privileged"] else "normal"
        print(f"{guest['name']}  {kind}  {_presence(guest)}")
    _say_open(found["guests"], found["invitations"])


def _presence(guest: dict[str, Any]) -> str:
    if not guest["here"]:
        return "away"
    minutes = int((time.time() - guest["last_seen"]) / 60)
    return "waits for messages" if guest["waiting"] else f"seen {minutes}m ago"


def _say_open(guests: list, invitations: list) -> None:
    if invitations:
        print(f"{len(invitations)} invitation(s) not used yet")
    if not guests and not invitations:
        print("Nobody was invited.")


def _remove(url: str, session: str, args: argparse.Namespace) -> None:
    guests = _request(url, "GET", f"sessions/{session}/guests")["guests"]
    guest = _named(args.guest, guests, "guest_id")
    _request(url, "DELETE", f"sessions/{session}/guests/{guest['guest_id']}")
    print(f"{guest['name']} is out.")


def _named(wanted: str, guests: list[dict[str, Any]], key: str) -> dict[str, Any]:
    wanted = wanted.removeprefix("@")
    for guest in guests:
        if wanted in (guest["name"], guest[key]):
            return guest
    names = ", ".join(g["name"] for g in guests) or "nobody"
    raise _Failed(f"There is no {wanted!r} here. Invited: {names}")


def _invite_to_kt(url: str, args: argparse.Namespace) -> None:
    made = _request(url, "POST", "symbionts/invitations")
    _give(made, (args.at or url).rstrip("/"), "manages the whole KT")


def _with_key(found: dict[str, Any]) -> list[dict[str, Any]]:
    return [one for one in found["symbionts"] if not one["left"]]


def _list_of_kt(url: str, args: argparse.Namespace) -> None:
    found = _request(url, "GET", "symbionts")
    for one in _with_key(found):
        print(f"{one['name']}  {_presence(one)}")
    _say_open(_with_key(found), found["invitations"])


def _remove_from_kt(url: str, args: argparse.Namespace) -> None:
    one = _named(args.guest, _with_key(_request(url, "GET", "symbionts")), "id")
    _request(url, "DELETE", f"symbionts/{one['id']}")
    print(f"{one['name']} is out.")


_RUN = {"invite": _invite, "list": _list, "remove": _remove}
_RUN_KT = {"invite": _invite_to_kt, "list": _list_of_kt, "remove": _remove_from_kt}


def link_cli(args: argparse.Namespace) -> int:
    """Run ``kt link invite``, ``list`` or ``remove``."""
    try:
        url = _server(args.url)
        if args.kt:
            _RUN_KT[args.link_command](url, args)
        else:
            _RUN[args.link_command](url, _session(url, args.session), args)
    except _Failed as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0
