"""What those who manage the whole KT ask the user, beside an attached session: agents outside
KT and Gems.

They sit in no session or in one of their own, so their questions are read from the server and stand in the same
queue as those of the creatures, under their own name.
"""

import asyncio
from typing import TYPE_CHECKING, Any

from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.terminal.ktui.asked.card import unsent
from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network.address import named

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.remote.session import RemoteSession
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

logger = get_logger(__name__)

# How often the lists are read without the server saying that they changed, and with.
LOOKS_EVERY, SELDOM = 5.0, 60.0
SYMBIONTS, GEMS = "/api/symbionts", "/api/gems"


class Asker:
    """One of them where the queue expects the view of a creature: it has no conversation
    here, so what is told of it goes into the one on screen."""

    # Its name is always said: it is none of those on screen.
    is_outside = True

    def __init__(self, shell: "KtuiShell", name: str) -> None:
        self.shell = shell
        self.name = name

    @property
    def creature_id(self) -> str:
        """Files are read through a creature on screen: the server gives any of them."""
        return self.shell.focused.view.creature_id

    @property
    def media(self) -> Any:
        return self.shell.focused.view.media

    def job(self, _job_id: str) -> None:
        return None

    def render(self, *what: Any) -> None:
        self.shell.focused.view.render(*what)


class _Desk:
    """Takes the answers to what one of them asks, at the address ``path``."""

    def __init__(self, managers: "Managers", path: str) -> None:
        self._managers = managers
        self._path = path

    def submit_reply_with_status(self, reply: UIReply) -> tuple[bool, str]:
        self._managers.send(self._path, reply)
        return True, "sent"


class Managers:
    def __init__(self, shell: "KtuiShell", session: "RemoteSession") -> None:
        self.shell = shell
        self.session = session
        # by the address of each in the server
        self._askers: dict[str, tuple[Asker, _Desk]] = {}
        # Answered here: a list read just before may still have them.
        self._answered: set[str] = set()
        # How many messages to the user were told of, by address.
        self._told: dict[str, int] = {}

    async def follow(self) -> None:
        """Look for questions and messages until it is cancelled."""
        looks = {
            "symbionts": self._look_outside,
            "gems": self._look_at_gems,
            "open_sessions": lambda: self.shell.elsewhere.look(self.session),
        }
        await self.shell.mounted.wait()
        changed = set(looks)
        while True:
            await asyncio.gather(*(looks[kind]() for kind in changed))
            changed = await self._changed() or set(looks)

    async def _changed(self) -> set[str]:
        """The lists the server has news of; none when it is time to read all again."""
        session = self.session
        try:
            wait = SELDOM if session.hears else LOOKS_EVERY
            await asyncio.wait_for(session.asked_news.wait(), wait)
        except asyncio.TimeoutError:
            return set()
        session.asked_news.clear()
        changed, session.asked = session.asked, set()
        return changed

    async def _look_outside(self) -> None:
        if (listed := await self._read(SYMBIONTS)) is None:
            return
        rows = [one for one in listed["symbionts"] if not one["left"]]
        self._show(SYMBIONTS, rows)
        for one in rows:
            self._tell(one)

    async def _look_at_gems(self) -> None:
        if (gems := await self._read(GEMS)) is None:
            return
        # One whose session is on screen asks there.
        here = self.session.session_id
        self._show(GEMS, [g for g in gems if g["session_id"] != here])

    async def _read(self, path: str) -> Any:
        """None when the server does not give it, as one that others may not manage."""
        try:
            return await self.session.get(path)
        except RemoteError as exc:
            logger.debug("managers not read", path=path, error=str(exc))
            return None

    def _show(self, path: str, managers: list[dict[str, Any]]) -> None:
        """All of ``path`` that are there now, with what each asks."""
        there = {f"{path}/{named(one['id'])}": one for one in managers}
        for address, one in there.items():
            open_ = [e for e in one["questions"] if e["id"] not in self._answered]
            if address not in self._askers:
                if not open_:
                    continue
                desk = _Desk(self, address)
                self._askers[address] = Asker(self.shell, one["name"]), desk
            self._hold(*self._askers[address], open_)
        gone = [a for a in self._askers if a.startswith(path) and a not in there]
        for address in gone:
            asker, _ = self._askers.pop(address)
            for pending in [
                p for p in self.shell.interactions.items if p.view is asker
            ]:
                self.shell.interactions.supersede(pending.id, "cancelled")

    def _hold(self, asker: Asker, desk: _Desk, asked: list[dict[str, Any]]) -> None:
        queue = self.shell.interactions
        events = [
            OutputEvent(
                type=entry["type"],
                interactive=True,
                id=entry["id"],
                payload={**entry["spec"], "asked_at": entry["at"]},
            )
            for entry in asked
        ]
        queue.hold(asker, desk, events)
        for event in events:
            if said := event.payload.get("said"):
                queue.remarked(str(event.id), said)

    def _tell(self, symbiont: dict[str, Any]) -> None:
        """Say that it wrote to the user, once for each time it did."""
        count, told = symbiont["unread"], self._told.get(symbiont["id"], 0)
        self._told[symbiont["id"]] = count
        last = symbiont.get("last") or {}
        if count > told and last.get("what") == "wrote" and last.get("to") == "user":
            text = say(
                "{name} writes to you: {text} · /invite, then enter on it, to answer",
                name=symbiont["name"],
                text=last["text"],
            )
            self.shell.focused.view.render("notice", text, "accent", None)

    def send(self, path: str, reply: UIReply) -> None:
        self._answered.add(reply.event_id)
        self.session.spawn(self._send(path, reply))

    async def _send(self, path: str, reply: UIReply) -> None:
        values = dict(reply.values or {})
        body = {"action": reply.action_id, "values": values}
        try:
            await self.session.post(f"{path}/questions/{named(reply.event_id)}", body)
        except RemoteError as exc:
            self._answered.discard(reply.event_id)
            self.shell.app.notify(one_line(exc.detail, 120), "error")
            if text := unsent(values):
                said = say("not sent: {text}", text=text)
                self.shell.focused.view.render("notice", said, "warning", None)
            return
        self.shell.interactions.answered(reply.event_id, reply.action_id, values)


__all__ = ["LOOKS_EVERY", "Asker", "Managers"]
