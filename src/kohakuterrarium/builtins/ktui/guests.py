"""Agents outside KT (``/invite``, ``i`` on the Graph page): invite one into the session or to
manage the whole KT, see who was invited, take one out. They come in through the KT server.
"""

import asyncio
import time
from datetime import datetime
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Card, Confirm, Picker

from kohakuterrarium.builtins.ktui.format import one_line
from kohakuterrarium.builtins.ktui.remote_errors import RemoteError
from kohakuterrarium.link.lines import JoinLines, join_lines
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

logger = get_logger(__name__)

MARK = "◇"
# while the line to give away is shown, whether it was used is read this often (seconds)
LOOKS_EVERY = 2.0
INVITED = "invited (enter: remove)"
NO_SERVER = (
    "An agent outside KT joins through a KT server, and this session runs in ktui itself.\n\n"
    "Start one there with `kt ui --daemon <creature>`. A saved session can be opened in the web "
    "page of `kt serve`; `kt attach` then shows it here."
)
KINDS = (
    {
        "label": "Normal",
        "detail": "talks with every creature, adds and manages its own",
        "value": "invite:normal",
        "group": "invite an agent",
    },
    {
        "label": "Privileged",
        "detail": "may also change the whole graph",
        "value": "invite:privileged",
        "group": "invite an agent",
    },
)
WHOLE_KT = {
    "label": "The whole KT",
    "detail": "manages KT from outside: starts sessions, talks with every creature",
    "value": "invite:whole-kt",
    "group": "invite an agent",
}


def guest_of(creature: Any) -> dict[str, Any] | None:
    """Last contact and whether it waits, for a creature whose agent runs outside KT."""
    return getattr(creature, "guest", None)


def presence(guest: dict[str, Any]) -> str:
    """In a few words: whether a message reaches it at once."""
    if guest.get("waiting"):
        return "waits for messages"
    minutes = int((time.time() - (guest.get("last_seen") or time.time())) / 60)
    return f"seen {minutes}m ago" if minutes else "seen just now"


class Guests:
    def __init__(self, shell: "KtuiShell"):
        self.shell = shell

    async def open(self) -> None:
        """The kinds of invitation, then who was invited."""
        shell = self.shell
        if not getattr(shell.engine, "keeps_running", False):
            close = [{"id": "close", "label": "Close"}]
            title = "Invite an agent outside KT"
            await shell.panel(Card(title=title, body=NO_SERVER, actions=close))
            return
        try:
            listed = await shell.engine.guests()
            kinds = [*KINDS, WHOLE_KT] if listed.get("manageable") else KINDS
            items = [*kinds, *_guests(listed), *_invitations(listed)]
            title = "Agents outside KT (Claude Code, Codex, …)"
            answer = await shell.panel(Picker(items=items, title=title, max_visible=10))
            verb, _, what = str(answer or "").partition(":")
            if verb == "invite":
                await self._invite(what)
            elif verb:
                rows = [*listed["guests"], *listed["invitations"]]
                row = next(r for r in rows if r["guest_id"] == what)
                await self._take_out(row)
        except RemoteError as exc:
            logger.warning("guests not changed", error=str(exc))
            shell.app.notify(one_line(exc.detail, 120), "error")

    async def _take_out(self, row: dict[str, Any]) -> None:
        shell, name, manages = self.shell, row.get("name"), row.get("whole_kt")
        question = "Take back this invitation?"
        if name:
            place = "KT" if manages else "the session"
            question = f"Remove {name} from {place}?"
        if not await shell.panel(Confirm(question=question)):
            return
        engine = shell.engine
        await (engine.remove_manager if manages else engine.remove_guest)(
            row["guest_id"]
        )
        shell.sync_creatures()
        done = f"removed {name}" if name else "the invitation is taken back"
        shell.app.notify(done, "success")

    # -- the invitation ---------------------------------------------------

    async def _invite(self, kind: str) -> None:
        """Shows the line to give away until it is used, or the card is closed."""
        shell, engine = self.shell, self.shell.engine
        if kind == "whole-kt":
            made = await engine.invite_manager()
        else:
            made = await engine.invite_guest(kind == "privileged")
        lines = join_lines(made["code"], engine.session.base_url)
        used = asyncio.create_task(self._used(made["guest_id"]))
        with_kt = True
        try:
            while not used.done():
                panel = asyncio.create_task(shell.panel(_card(made, lines, with_kt)))
                await asyncio.wait({used, panel}, return_when=asyncio.FIRST_COMPLETED)
                if not panel.done():
                    panel.cancel()
                    await asyncio.wait({panel})
                    break
                match panel.result():
                    case "copy":
                        shell.app.copy(_text(lines, with_kt))
                    case "machine":
                        with_kt = not with_kt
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
                listed = await self.shell.engine.guests()
            except RemoteError as exc:
                logger.debug("guests not read", error=str(exc))
                continue
            if all(i["guest_id"] != guest_id for i in listed["invitations"]):
                await self.shell.engine.session.refresh_creatures()
                return


def _guests(listed: dict[str, Any]) -> list[dict]:
    return [
        {
            "label": f"{MARK} {g['name']}",
            "detail": f"{_kind(g)} · {presence(g) if g['here'] else 'away'}",
            "value": f"guest:{g['guest_id']}",
            "group": INVITED,
        }
        for g in listed["guests"]
    ]


def _invitations(listed: dict[str, Any]) -> list[dict]:
    return [
        {
            "label": "not used yet",
            "detail": f"{_kind(i)} · until {_until(i)}",
            "value": f"invitation:{i['guest_id']}",
            "group": INVITED,
        }
        for i in listed["invitations"]
    ]


def _kind(guest: dict[str, Any]) -> str:
    if guest.get("whole_kt"):
        return "manages KT"
    return "privileged" if guest["privileged"] else "normal"


def _until(invitation: dict[str, Any]) -> str:
    return f"{datetime.fromtimestamp(invitation['expires_at']):%H:%M}"


def _text(lines: JoinLines, with_kt: bool) -> str:
    return lines.join if with_kt else f"{lines.fetch}\n{lines.run}"


def _card(made: dict[str, Any], lines: JoinLines, with_kt: bool) -> Card:
    other = "It is on a machine without KT" if with_kt else "It is on a machine with KT"
    return Card(
        title=f"Give this to the agent ({_kind(made)})",
        body=f"```\n{_text(lines, with_kt)}\n```\n\nWorks once, until {_until(made)}. "
        "This closes when the agent has joined.",
        actions=[
            {"id": "copy", "label": "Copy"},
            {"id": "machine", "label": other},
            {"id": "close", "label": "Close"},
        ],
    )
