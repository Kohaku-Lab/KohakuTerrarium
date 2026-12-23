"""``kt link``: invite an agent outside KT into a session of the running server.

This is the user's side; the invited agent uses ``kt-link``.
"""

import argparse
import os
import sys
import time
from typing import Any

import httpx

from kohakuterrarium.cli.serve import _current_runtime, loopback_url
from kohakuterrarium.link import client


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
    remove = commands.add_parser("remove", help="Take an agent out of a session")
    remove.add_argument("guest", help="its name")
    for command in (invite, listing, remove):
        command.add_argument(
            "--session", default="", help="id or name; not needed when one is open"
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
            f"{url}/api/sessions/{path}",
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
    rows = _request(url, "GET", "active")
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
        f"{session}/guests/invitations",
        json={"privileged": args.privileged},
    )
    address = (args.at or url).rstrip("/")
    at = "" if address == client.DEFAULT_URL else f" --at {address}"
    kind = "privileged" if made["privileged"] else "normal"
    print(f"Give this to the agent ({kind}, once, within 10 minutes):\n")
    print(f"  kt-link join {made['code']}{at}\n")
    print("On a machine without KT it first needs the program:\n")
    print(f"  curl -fsSO {address}/api/link/kt-link.py")
    print(f"  python kt-link.py join {made['code']}{at or f' --at {address}'}")


def _list(url: str, session: str, args: argparse.Namespace) -> None:
    found = _request(url, "GET", f"{session}/guests")
    for guest in found["guests"]:
        state = "away"
        if guest["here"]:
            minutes = int((time.time() - guest["last_seen"]) / 60)
            state = "waits for messages" if guest["waiting"] else f"seen {minutes}m ago"
        kind = "privileged" if guest["privileged"] else "normal"
        print(f"{guest['name']}  {kind}  {state}")
    if found["invitations"]:
        print(f"{len(found['invitations'])} invitation(s) not used yet")
    if not found["guests"] and not found["invitations"]:
        print("Nobody was invited.")


def _remove(url: str, session: str, args: argparse.Namespace) -> None:
    guests = _request(url, "GET", f"{session}/guests")["guests"]
    wanted = args.guest.removeprefix("@")
    match = [g for g in guests if wanted in (g["name"], g["guest_id"])]
    if not match:
        names = ", ".join(g["name"] for g in guests) or "nobody"
        raise _Failed(f"There is no {wanted!r} here. Invited: {names}")
    _request(url, "DELETE", f"{session}/guests/{match[0]['guest_id']}")
    print(f"{match[0]['name']} is out.")


_RUN = {"invite": _invite, "list": _list, "remove": _remove}


def link_cli(args: argparse.Namespace) -> int:
    """Run ``kt link invite``, ``list`` or ``remove``."""
    try:
        url = _server(args.url)
        _RUN[args.link_command](url, _session(url, args.session), args)
    except _Failed as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0
