"""Taking a seat, coming back to it and giving it up."""

import argparse
import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.link.client.files import changed_at
from kohakuterrarium.link.client.hooks import unhook
from kohakuterrarium.link.client.news import LOOK, hand_over
from kohakuterrarium.link.client.printing import add_note, show_messages
from kohakuterrarium.link.client.program import agent_process, agent_session, runs
from kohakuterrarium.link.client.seats import (
    Place,
    can_keep_a_seat,
    my_place,
    new_place,
    places,
)
from kohakuterrarium.link.client.server import DEFAULT_URL, LinkError, post
from kohakuterrarium.link.client.texts import (
    as_typed,
    codex_rules,
    instructions,
    own_command,
)
from kohakuterrarium.link.client.waking import set_up_waking

# An agent whose program is not known and that ran no command for so long has ended.
_GONE_AFTER = 600.0


def join_cmd(args: argparse.Namespace) -> None:
    url = (args.at or os.environ.get("KT_LINK_URL") or DEFAULT_URL).rstrip("/")
    can_keep_a_seat()
    line = hashlib.sha256(
        re.sub("[^a-z0-9]", "", args.code.lower()).encode()
    ).hexdigest()
    held = next((p for p in places() if p.load().get("line") == line), None)
    if held and _is_free(held):
        _come_back(held, args)
        return
    try:
        seat = post(url, "join", {"code": args.code, "name": args.name})
    except LinkError as exc:
        if held is None:
            raise
        mine = as_typed(f"kt-link --as {held.label} who")
        raise LinkError(
            f"{exc} An agent on this machine holds its place; if that is you: `{mine}`"
        ) from exc
    place = new_place(seat["name"])
    place.update(
        url=url,
        key=seat["key"],
        name=seat["name"],
        session=seat["session"],
        cursor=seat["cursor"],
        seen=[],
        whole_kt=bool(seat.get("whole_kt")),
        privileged=bool(seat["privileged"]),
        line=line,
        **_who_sits_here(),
    )
    _welcome(place, args)


def _who_sits_here() -> dict[str, Any]:
    """What a seat keeps of the agent that uses it."""
    return {
        "agent": agent_session(),
        "process": agent_process(),
        "folder": os.getcwd(),
        "program": own_command(),
        # How the one that sat here before was woken.
        "waited": False,
        "beside": None,
    }


def _welcome(place: Place, args: argparse.Namespace, first: str = "") -> None:
    """Tell the agent where it is, ``first`` and how to talk there, and set up what wakes
    it."""
    data = place.load()
    if data["whole_kt"]:
        print(f"You are {data['name']} and manage the whole KT.")
    else:
        kind = "privileged" if data["privileged"] else "normal"
        print(f"You are {data['name']} in the session {data['session']} ({kind}).")
    if place.label != data["name"]:
        print(f"On this machine use --as {place.label}.")
    if first:
        add_note(first)
    woken, obstacle = ("", "") if args.no_wake else set_up_waking(place)
    if obstacle:
        add_note(f"\nYou have joined. One thing is missing. {obstacle}\n")
    print("How it works here:\n")
    print(instructions(data["whole_kt"], woken), end="")
    print(codex_rules(woken, bool(obstacle)), end="")
    print(as_typed("\nThat is all. Later `kt-link skill` prints it again."))


def _is_free(place: Place) -> bool:
    """Whether the agent that runs this command may go on in a seat: it is its own, or
    whoever sat there has ended."""
    data = place.load()
    agent, process = data.get("agent"), data.get("process") or 0
    if agent and agent == agent_session():
        return True
    if process:
        return process == agent_process() or not runs(process)
    # Of another program only its commands are known.
    last = max(place.last_used(), changed_at(place.path))
    return time.time() - last > _GONE_AFTER and not place.is_listening()


def _come_back(place: Place, args: argparse.Namespace) -> None:
    """Go on in the seat this line gave before."""
    if hook := place.load().get("hook"):
        unhook(Path(hook), place.label)
    before = {k: place.load().get(k) for k in ("agent", "folder")}
    data = place.update(**_who_sits_here())
    place.use()
    closed = ""
    try:
        news = place.ask("wait", cursor=data["cursor"], timeout=LOOK)
    except LinkError as exc:
        if exc.status != 409:
            raise
        closed, news = str(exc), {"messages": [], "cursor": data["cursor"]}
    messages = [m for m in news["messages"] if m["id"] not in data.get("seen", [])]
    print("You were here before and have your place again.")
    _welcome(place, args, closed)
    if closed:
        return
    known = [m["id"] for m in messages]
    again = place.ask("again", without=known, before=before, now=agent_session())
    if again["messages"]:
        print("\nThis was said here before you came back, the newest last:")
        show_messages(again["messages"], data["name"], False)
        print(as_typed(again["text"]))
    if messages:
        print("\nWhat came meanwhile:")
        hand_over(data, messages, False)
        place.update(cursor=news["cursor"], seen=[])


def status_cmd(args: argparse.Namespace) -> None:
    rows = [{"as": p.label, **p.load()} for p in places()]
    shown = ("as", "name", "session", "url", "folder")
    rows = [{key: row.get(key, "") for key in shown} for row in rows]
    if args.json:
        print(json.dumps(rows))
        return
    for row in rows:
        print(f"{row['as']}: {row['name']} in {row['session']} at {row['url']}")
    if not rows:
        print("You are in no session.")


def leave_cmd(args: argparse.Namespace) -> None:
    place = my_place(args.as_name)
    # What waits for messages must know it before KT ends the seat.
    hook = place.update(leaving=True).get("hook")
    try:
        place.ask("leave")
    except BaseException:
        if place.path.exists():
            place.update(leaving=False)
        raise
    place.forget()
    print(f"You left. The hook is out of {hook}." if hook else "You left.")
