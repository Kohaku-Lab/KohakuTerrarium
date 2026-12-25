"""Connecting Claude Code, Codex, agy and others (``/invite``, ``i`` on the Graph page): as a
creature of this team, into the session from its own window, or to manage the whole KT. The
last two come in through the KT server: who is here, where and what each did last; write to
one, take one out.
"""

import asyncio
from collections.abc import Awaitable
from datetime import datetime
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Card, Picker, Prompt

from kohakuterrarium.external.types import is_guest
from kohakuterrarium.studio.symbionts.messages import last_deed
from kohakuterrarium.terminal.ktui.around.moving import offer_server
from kohakuterrarium.terminal.ktui.around.outside import Outside
from kohakuterrarium.terminal.ktui.asked.card import shown_message
from kohakuterrarium.terminal.ktui.format import one_line, said_line
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.setup import as_creature
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

logger = get_logger(__name__)

MARK = "◇"
# the lines of a screen that has room for the whole text to give away and its buttons
WHOLE_TEXT_FROM = 42
# while the text to give away is shown, whether it was used is read this often (seconds)
LOOKS_EVERY = 2.0
# as long as no server answers
NOBODY: dict[str, Any] = {"guests": [], "invitations": [], "manageable": False}
# How much of the record of one that manages KT its card shows.
RECORD_ROWS, RECORD_WIDTH = 5, 160
HERE = "here (enter: look, write, take out)"
INVITED = "invitations (enter: take back)"
NO_SERVER = (
    "An agent outside KT joins through the KT server. Let this session go on there?"
)
CONNECT = "connect one: what shall it do?"
AS_CREATURE = {
    "label": "Work in this team",
    "detail": "KT starts it: Claude Code, Antigravity, or a creature with your ChatGPT models",
    "value": "connect:creature",
    "group": CONNECT,
}
INTO_SESSION = {
    "label": "Come into this session",
    "detail": "from its own window: Claude Code, Codex, agy or any other agent",
    "value": "connect:session",
    "group": CONNECT,
}
WHOLE_KT = {
    "label": "Manage the whole KT",
    "detail": "from its own window: starts sessions, talks with every creature",
    "value": "connect:whole-kt",
    "group": CONNECT,
}
KINDS = (
    {
        "label": "Normal",
        "detail": "talks with every creature, adds and manages its own",
        "value": "normal",
    },
    {
        "label": "Privileged",
        "detail": "may also change the whole graph",
        "value": "privileged",
    },
)


LATER = (
    "{name} has not been listening since {since} and reads this when it looks again."
)
NOW = "To have it read now, tell it in its own program: read KT."
LATER_BUSY = "{name} has been busy since {since} and reads this when it is done."


def guest_of(creature: Any) -> dict[str, Any] | None:
    """Last contact and whether it waits, for a creature whose agent runs outside KT."""
    if hasattr(creature, "guest"):
        return creature.guest
    return creature.agent.presence() if is_guest(creature) else None


def presence(guest: dict[str, Any]) -> str:
    """In a few words: whether a message reaches it at once, else since when not."""
    if guest.get("waiting"):
        return say("waits for messages")
    said = "busy since {since}" if guest.get("works") else "not listening since {since}"
    return say(said, since=_since(guest))


def _since(guest: dict[str, Any]) -> str:
    since = datetime.fromtimestamp(guest.get("deaf_since") or guest["last_seen"])
    today = since.date() == datetime.now().date()
    return f"{since:%H:%M}" if today else f"{since:%Y-%m-%d %H:%M}"


def reads_later(guest: dict[str, Any], name: str) -> str:
    """When it reads what it was just sent; empty while it listens."""
    if guest.get("waiting"):
        return ""
    said = LATER_BUSY if guest.get("works") else LATER
    return say(said, name=name, since=_since(guest))


def unheard_words(creature: Any) -> str:
    """:func:`reads_later` for a creature that has words of the user it has not read, and
    what the user can do."""
    guest = guest_of(creature)
    if not guest or not guest.get("unheard"):
        return ""
    said = reads_later(guest, creature.name)
    return said if not said or guest.get("works") else f"{said} {say(NOW)}"


class Guests:
    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.calls = Outside(shell.kt)

    async def open(self) -> None:
        """Who came in, and the three ways to connect one."""
        shell = self.shell
        try:
            listed = await self._listed()
            ways = [AS_CREATURE, INTO_SESSION]
            if listed["manageable"]:
                ways.append(WHOLE_KT)
            offered = [_said(way) for way in ways]
            items = [*_guests(listed), *_invitations(listed), *offered]
            title = say("Connect Claude Code, Codex, agy …")
            answer = await shell.panel(Picker(items=items, title=title, max_visible=10))
            verb, _, what = str(answer or "").partition(":")
            if what == "creature":
                edits = shell.chrome.pages.graph.edits
                edits.start(self._add(edits.add_creature(as_creature.ask)))
            elif what == "session" and not self.calls.here:
                await offer_server(shell, title, NO_SERVER, "/invite")
            elif verb == "connect":
                await self._connect(what)
            elif verb:
                rows = [*listed["guests"], *listed["invitations"]]
                row = next(r for r in rows if r["guest_id"] == what)
                if verb == "invitation":
                    await self._take_out(row)
                else:
                    await self._look_at(row)
        except RemoteError as exc:
            logger.warning("guests not changed", error=str(exc))
            shell.app.notify(one_line(exc.detail, 120), "error")

    async def _add(self, adding: Awaitable[str]) -> None:
        """Shows the conversation of the creature that was added, if one is shown now."""
        shell, name = self.shell, await adding
        shell.sync_creatures()
        ids = [cid for cid, entry in shell.entries.items() if entry.view.name == name]
        if name and ids and shell.chrome.chatting:
            shell.chrome.open(f"creature:{ids[-1]}")

    async def _listed(self) -> dict[str, Any]:
        """Who came in. A session that runs in ktui itself needs no server for a creature
        of its team, so there the reason is only told when the server does not answer.
        """
        try:
            return await self.calls.guests(everywhere=True)
        except RemoteError as exc:
            if self.calls.here:
                raise
            self.shell.kt.refused(exc)
            return NOBODY

    async def _connect(self, where: str) -> None:
        """Invites one into this session, with the rights that are chosen, or into KT."""
        if where == "whole-kt":
            await self._invite(where)
            return
        items = [_said(kind) for kind in KINDS]
        title = say("What may it do in this session?")
        if kind := await self.shell.panel(Picker(items=items, title=title)):
            await self._invite(str(kind))

    async def _look_at(self, guest: dict[str, Any]) -> None:
        """One of them: where it is, what it did, and what can be done with it."""
        shell = self.shell
        manages, here = guest.get("whole_kt"), guest["guest_id"] in shell.entries
        actions = []
        if manages:
            actions.append({"id": "write", "label": say("Write to it")})
        elif here:
            actions.append({"id": "open", "label": say("Open its conversation")})
        actions += [
            {"id": "remove", "label": say("Take it out")},
            {"id": "close", "label": say("Close")},
        ]
        lines = [f"{where(guest)} · {_here(guest)}"]
        if manages:
            record = await self.calls.outside_record(guest["guest_id"])
            said = [words for one in record if (words := entry_words(one, guest))]
            lines += said[-RECORD_ROWS:]
        elif last := last_words(guest):
            lines.append(last)
        title = f"{MARK} {guest['name']}"
        card = Card(title=title, body="\n\n".join(lines), actions=actions)
        match await shell.panel(card):
            case "remove":
                await self._take_out(guest)
            case "open":
                shell.chrome.open(f"creature:{guest['guest_id']}")
            case "write":
                text = await shell.panel(
                    Prompt(question=say("Write to {name}", name=guest["name"]))
                )
                if text and str(text).strip():
                    await self.calls.write_outside(guest["guest_id"], str(text))
                    if later := reads_later(guest, guest["name"]):
                        shell.app.notify(later, "warning")
                    else:
                        said = say("{name} has it", name=guest["name"])
                        shell.app.notify(said, "success")

    async def _take_out(self, row: dict[str, Any]) -> None:
        shell, name, manages = self.shell, row.get("name"), row.get("whole_kt")
        if manages:
            await self.calls.remove_manager(row["guest_id"])
        else:
            await self.calls.remove_guest(row["guest_id"], row.get("session_id") or "")
        shell.sync_creatures()
        done = (
            say("removed {name}", name=name)
            if name
            else say("the invitation is taken back")
        )
        shell.app.notify(done, "success")

    # -- the invitation ---------------------------------------------------

    async def _invite(self, kind: str) -> None:
        """Shows the text to give away until it is used, or the card is closed."""
        shell = self.shell
        if kind == "whole-kt":
            made = await self.calls.invite_manager()
        else:
            made = await self.calls.invite_guest(kind == "privileged")
        used = asyncio.create_task(self._used(made["guest_id"]))
        try:
            while not used.done():
                panel = asyncio.create_task(shell.panel(_card(made, shell.size[1])))
                await asyncio.wait({used, panel}, return_when=asyncio.FIRST_COMPLETED)
                if not panel.done():
                    panel.cancel()
                    await asyncio.wait({panel})
                    break
                match panel.result():
                    case "copy":
                        shell.app.copy(made["text"])
                    case _:
                        return
        finally:
            used.cancel()
            await asyncio.gather(used, return_exceptions=True)
        shell.sync_creatures()

    async def _used(self, guest_id: str) -> None:
        """Returns once the invitation is not open any more."""
        while True:
            await asyncio.sleep(LOOKS_EVERY)
            try:
                listed = await self.calls.guests()
            except RemoteError as exc:
                logger.debug("guests not read", error=str(exc))
                continue
            if all(i["guest_id"] != guest_id for i in listed["invitations"]):
                await self.calls.refresh()
                return


def _said(kind: dict[str, str]) -> dict[str, str]:
    """A way in, or a kind of invitation, in the language of the user."""
    return {key: text if key == "value" else say(text) for key, text in kind.items()}


def _guests(listed: dict[str, Any]) -> list[dict]:
    return [
        {
            "label": f"{MARK} {g['name']}",
            "detail": " · ".join(
                part for part in (where(g), _here(g), last_words(g)) if part
            ),
            "value": f"guest:{g['guest_id']}",
            "group": say(HERE),
        }
        for g in listed["guests"]
    ]


def where(guest: dict[str, Any]) -> str:
    """Whether it manages the whole KT, or which session it is in and as what."""
    if guest.get("session"):
        in_ = say("in {session}", session=one_line(guest["session"], 40))
        return f"{in_} · {_kind(guest)}"
    if guest.get("whole_kt"):
        return _kind(guest)
    return f"{say('in this session')} · {_kind(guest)}"


def _here(guest: dict[str, Any]) -> str:
    return presence(guest) if guest["here"] else say("away")


def last_words(guest: dict[str, Any]) -> str:
    """What it did last, in one line; empty when that is not known."""
    last = guest.get("last")
    if not last:
        return ""
    return deed_words(last["what"], last["to"], said_line(last["text"], RECORD_WIDTH))


def deed_words(what: str, to: str, text: str) -> str:
    match what:
        case "wrote" if to == "user":
            return say("wrote to you: {text}", text=text)
        case "wrote":
            return say("wrote to {to}: {text}", to=to, text=text)
        case "asked":
            return say("asked you: {text}", text=text)
        case "used":
            return say("used {tool}", tool=text)
        case "joined":
            return say("joined")
        case "closed":
            return text
    return f"{to}: {text}" if to else text


def entry_words(entry: dict[str, Any], symbiont: dict[str, Any]) -> str:
    """One entry of the record of one that manages KT, in one line; empty for one that says
    nothing to a user."""
    if entry["kind"] == "closed":
        return ""
    clock = f"{datetime.fromtimestamp(entry['at']):%H:%M}"
    if entry["kind"] in ("user", "answered"):
        text = " ".join(shown_message(entry.get("text") or "").split())
        said = say("you: {text}", text=text)
    else:
        deed = last_deed([entry], symbiont["name"])
        if deed is None:
            return ""
        said = deed_words(
            deed["what"], deed["to"], said_line(deed["text"], RECORD_WIDTH)
        )
    return one_line(f"{clock}  {said}", RECORD_WIDTH)


def _invitations(listed: dict[str, Any]) -> list[dict]:
    return [
        {
            "label": say("not used yet"),
            "detail": say("{kind} · until {until}", kind=_kind(i), until=_until(i)),
            "value": f"invitation:{i['guest_id']}",
            "group": say(INVITED),
        }
        for i in listed["invitations"]
    ]


def _kind(guest: dict[str, Any]) -> str:
    if guest.get("whole_kt"):
        return say("manages KT")
    return say("privileged" if guest["privileged"] else "normal")


def _until(invitation: dict[str, Any]) -> str:
    return f"{datetime.fromtimestamp(invitation['expires_at']):%H:%M}"


def _card(made: dict[str, Any], height: int) -> Card:
    """The text to give away; on a low screen its first lines, so that the buttons have room."""
    text, more = made["text"], ""
    if height < WHOLE_TEXT_FROM and "kt-link join" in text:
        head, _join, rest = text.partition("kt-link join")
        text = f"{head}kt-link join{rest.partition(chr(10))[0]}\n"
        more = "\n\n" + say(
            "Copy takes the rest of the text too: how the agent gets the program, and how it hears you."
        )
    return Card(
        title=say(
            "Paste this into your chat with the agent ({kind})", kind=_kind(made)
        ),
        body=say(
            "```\n{text}```\n\nAdd what you want from it. Works once, until {until}. This closes when the agent has joined.",
            text=text,
            until=_until(made),
        )
        + more,
        actions=[
            {"id": "copy", "label": say("Copy")},
            {"id": "close", "label": say("Close")},
        ],
    )
